import os
import json
import re
import datetime
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, Request, HTTPException, Body, Depends, status
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from dotenv import load_dotenv
import httpx
from sqlalchemy import create_engine, Column, Integer, String, Float, ForeignKey, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from passlib.context import CryptContext
from jose import JWTError, jwt

# Load environment variables
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

PORT = int(os.getenv("PORT", 3000))
HOST = os.getenv("HOST", "127.0.0.1")
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")
DATA_PATH = os.path.join(ROOT_DIR, "data.json")
DATA_EN_PATH = os.path.join(ROOT_DIR, "data_en.json")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
GEMINI_MODEL_CANDIDATES = list(dict.fromkeys([GEMINI_MODEL, "gemini-2.0-flash", "gemini-1.5-flash"]))

# Security settings
SECRET_KEY = os.getenv("SECRET_KEY", "edupath-az-secret-key-12345")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7 # 1 week

# Database setup
DATABASE_URL = "sqlite:///./edupath.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Models
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)

class Profile(Base):
    __tablename__ = "profiles"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    gpa = Column(Float, nullable=True)
    language = Column(String, nullable=True)
    field = Column(String, nullable=True)
    target_countries = Column(String, nullable=True)
    budget = Column(String, nullable=True)

Base.metadata.create_all(bind=engine)

# Security
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.datetime.utcnow() + datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise credentials_exception
    return user

app = FastAPI(title="EduPath AZ API")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

last_ai_error = None

# Helpers
def load_data(lang: str = "az"):
    path = DATA_EN_PATH if lang == "en" else DATA_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def normalize_text(value: str) -> str:
    return str(value or "").strip().lower()

def matches_query(record: Dict[str, Any], query: str) -> bool:
    if not query:
        return True
    
    haystack = [
        record.get("program_name"),
        record.get("host_university"),
        record.get("local_university"),
        record.get("degree"),
        record.get("field_of_study"),
        record.get("financial_coverage"),
        record.get("deadline"),
        record.get("requirements", {}).get("language"),
        record.get("requirements", {}).get("other")
    ]
    haystack = " ".join(filter(None, haystack)).lower()
    return query in haystack

def apply_common_filters(records: List[Dict[str, Any]], q: str = None, degree: str = None, country: str = None, local_university: str = None) -> List[Dict[str, Any]]:
    query = normalize_text(q)
    degree = normalize_text(degree)
    country = normalize_text(country)
    local_university = normalize_text(local_university)

    filtered = []
    for record in records:
        matches_degree = not degree or degree in normalize_text(record.get("degree"))
        matches_country = not country or country in normalize_text(record.get("host_university"))
        matches_university = not local_university or local_university in normalize_text(record.get("local_university"))
        
        if matches_query(record, query) and matches_degree and matches_country and matches_university:
            filtered.append(record)
    return filtered

def build_home_stats(data: Dict[str, Any]) -> Dict[str, Any]:
    programs = len(data.get("affordable_eu_programs", []))
    scholarships = len(data.get("government_scholarships", []))
    erasmus = len(data.get("erasmus_partnerships", []))
    
    countries = set()
    all_items = data.get("affordable_eu_programs", []) + data.get("erasmus_partnerships", []) + data.get("government_scholarships", [])
    for item in all_items:
        host = item.get("host_university", "")
        parts = [p.strip() for p in host.replace(",", "|").split("|") if p.strip()]
        countries.update(parts)
        
    return {
        "programs": programs,
        "scholarships": scholarships,
        "erasmus": erasmus,
        "countries": len(countries)
    }

def get_all_records(lang: str = "az"):
    data = load_data(lang)
    return (
        data.get("affordable_eu_programs", []) +
        data.get("government_scholarships", []) +
        data.get("erasmus_partnerships", [])
    )

def get_record_by_id(record_id: str, lang: str = "az"):
    for item in get_all_records(lang):
        if item.get("id") == record_id:
            return item
    return None

def get_collection_by_id(record_id: str) -> str:
    if record_id.startswith("studyportals-eu-"):
        return "program"
    if record_id.startswith("gov-sch-"):
        return "scholarship"
    if record_id.startswith("erasmus-uni-"):
        return "erasmus"
    return "program"

def parse_budget(value: Any) -> float:
    match = re.search(r"(\d[\d,.]*)", str(value or ""))
    if not match:
        return float('inf')
    return float(match.group(1).replace(",", ""))

def extract_tuition_amount(text: str) -> int:
    normalized = str(text or "").lower()
    if any(x in normalized for x in ["ödənişsiz", "pulsuz", "waiver", "free"]):
        return 0
    match = re.search(r"(\d{3,5})\s*eur", normalized)
    return int(match.group(1)) if match else 0

def score_program(program: Dict[str, Any], profile: Dict[str, Any]) -> int:
    score = 60
    countries = [c.strip().lower() for c in str(profile.get("targetCountries", "")).split(",") if c.strip()]
    host = str(program.get("host_university", "")).lower()
    field = str(program.get("field_of_study", "")).lower()
    requested_field = str(profile.get("field", "")).lower()
    budget = parse_budget(profile.get("budget"))
    tuition = extract_tuition_amount(program.get("financial_coverage"))

    if any(country in host for country in countries):
        score += 18
    
    if requested_field and (requested_field in field or (requested_field == "kompüter" and "it" in field) or (requested_field == "computer" and "it" in field)):
        score += 16
        
    if tuition <= budget:
        score += 10
        
    lang_profile = str(profile.get("language", "")).lower()
    if re.search(r"ielts 7|7\.5|toefl", lang_profile):
        score += 8
        
    try:
        if float(profile.get("gpa", 0)) >= 85:
            score += 8
    except:
        pass
        
    return min(score, 98)

def get_recommended_programs(profile: Dict[str, Any], limit: int = 3, lang: str = "az"):
    data = load_data(lang)
    programs = data.get("affordable_eu_programs", [])
    scored = []
    for p in programs:
        scored.append({**p, "match_score": score_program(p, profile)})
    
    scored.sort(key=lambda x: x["match_score"], reverse=True)
    return scored[:limit]

def build_program_context(programs: List[Dict[str, Any]]) -> str:
    lines = []
    for i, p in enumerate(programs):
        line = f"{i+1}. {p.get('program_name')} | {p.get('host_university')} | {p.get('degree')} | {p.get('field_of_study')} | {p.get('financial_coverage')} | {p.get('deadline')} | Lang: {p.get('requirements', {}).get('language', 'None')} | GPA: {p.get('requirements', {}).get('min_gpa', 'None')}"
        lines.append(line)
    return "\n".join(lines)

async def generate_gemini_text(prompt: str) -> str:
    global last_ai_error
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY missing")

    last_error = None
    async with httpx.AsyncClient() as client:
        for model_name in GEMINI_MODEL_CANDIDATES:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
                response = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}]
                    },
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    raise Exception(f"Gemini API error {response.status_code}: {response.text}")
                
                data = response.json()
                parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                text = "\n".join([p.get("text", "") for p in parts]).strip()
                
                if not text:
                    raise Exception("Gemini empty response")
                
                last_ai_error = None
                return text
            except Exception as e:
                last_error = e
                
    last_ai_error = {
        "message": str(last_error),
        "at": datetime.datetime.now().isoformat(),
        "configuredModel": GEMINI_MODEL,
        "attemptedModels": GEMINI_MODEL_CANDIDATES
    }
    raise HTTPException(status_code=500, detail=str(last_error))

# Auth Endpoints
@app.post("/auth/register")
async def register(
    email: str = Body(...),
    password: str = Body(...),
    gpa: Optional[float] = Body(None),
    language: Optional[str] = Body(None),
    field: Optional[str] = Body(None),
    targetCountries: Optional[str] = Body(None),
    budget: Optional[str] = Body(None),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.email == email).first()
    if user:
        raise HTTPException(status_code=400, detail="Email already registered")
    hashed_password = get_password_hash(password)
    db_user = User(email=email, hashed_password=hashed_password)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    
    # Create profile with provided data
    profile = Profile(
        user_id=db_user.id,
        gpa=gpa,
        language=language,
        field=field,
        target_countries=targetCountries,
        budget=budget
    )
    db.add(profile)
    db.commit()
    return {"status": "ok"}

@app.post("/auth/login")
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    access_token = create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/auth/me")
async def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    return {
        "email": current_user.email,
        "profile": {
            "gpa": profile.gpa,
            "language": profile.language,
            "field": profile.field,
            "targetCountries": profile.target_countries,
            "budget": profile.budget
        } if profile else None
    }

@app.post("/auth/profile")
async def update_profile(
    gpa: float = Body(None),
    language: str = Body(None),
    field: str = Body(None),
    targetCountries: str = Body(None),
    budget: str = Body(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        profile = Profile(user_id=current_user.id)
        db.add(profile)
    
    if gpa is not None: profile.gpa = gpa
    if language is not None: profile.language = language
    if field is not None: profile.field = field
    if targetCountries is not None: profile.target_countries = targetCountries
    if budget is not None: profile.budget = budget
    
    db.commit()
    return {"status": "ok"}

# API Endpoints
@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.get("/api/ai/status")
async def ai_status():
    return {
        "configured": bool(GEMINI_API_KEY),
        "model": GEMINI_MODEL,
        "attemptedModels": GEMINI_MODEL_CANDIDATES,
        "lastError": last_ai_error
    }

@app.get("/api/data")
async def get_data(lang: str = "az"):
    return load_data(lang)

@app.get("/api/home")
async def get_home(lang: str = "az"):
    return build_home_stats(load_data(lang))

@app.get("/api/scholarships")
async def get_scholarships(lang: str = "az", q: str = None, degree: str = None, country: str = None, local_university: str = None):
    data = load_data(lang)
    return apply_common_filters(data.get("government_scholarships", []), q, degree, country, local_university)

@app.get("/api/erasmus")
async def get_erasmus(lang: str = "az", q: str = None, degree: str = None, country: str = None, local_university: str = None):
    data = load_data(lang)
    return apply_common_filters(data.get("erasmus_partnerships", []), q, degree, country, local_university)

@app.get("/api/programs")
async def get_programs(lang: str = "az", q: str = None, degree: str = None, country: str = None, local_university: str = None, max_tuition: int = None):
    data = load_data(lang)
    records = data.get("affordable_eu_programs", [])
    filtered = apply_common_filters(records, q, degree, country, local_university)
    
    if max_tuition is not None:
        final_filtered = []
        for r in filtered:
            coverage = normalize_text(r.get("financial_coverage"))
            if any(x in coverage for x in ["ödənişsiz", "pulsuz", "waiver", "free"]):
                final_filtered.append(r)
                continue
            
            amount = extract_tuition_amount(r.get("financial_coverage"))
            if amount <= max_tuition:
                final_filtered.append(r)
        return final_filtered
    
    return filtered

@app.get("/api/detail")
async def get_detail(id: str, lang: str = "az"):
    record = get_record_by_id(id, lang)
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    return {
        "item": record,
        "type": get_collection_by_id(id)
    }

@app.post("/api/ai/recommendations")
async def ai_recommendations(lang: str = "az", body: Dict[str, Any] = Body(...)):
    profile = body.get("profile", {})
    recommendations = get_recommended_programs(profile, 3, lang)
    
    first = recommendations[0] if recommendations else None
    fallback_az = {
        "summary": f"{first.get('host_university')} və {first.get('program_name')} hazırkı profilinə ən uyğun görünür..." if first else "Profilinə əsasən uyğun proqramlar tapılıb...",
        "advice": "Sənədləri erkən hazırla...",
        "checklist": ["Rəsmi proqram səhifələrini shortlist et", "CV və transcript fayllarını hazırla"]
    }
    fallback_en = {
        "summary": f"{first.get('host_university')} and {first.get('program_name')} seem to be the best fit for your profile..." if first else "Suitable programs have been found based on your profile...",
        "advice": "Prepare your documents early...",
        "checklist": ["Shortlist official program pages", "Prepare CV and transcript files"]
    }
    fallback = fallback_en if lang == "en" else fallback_az
    
    prompt = [
        f"You are an international education mentor for EduPath AZ. Language: {lang}.",
        "Create a short, practical and sincere analysis based on user profile.",
        "Use ONLY the provided program context, do not invent facts.",
        "Respond in JSON format: {\"summary\":\"...\",\"advice\":\"...\",\"checklist\":[\"...\"],\"recommended_ids\":[\"...\"]}",
        f"Profile: GPA {profile.get('gpa')}, lang {profile.get('language')}, field {profile.get('field')}, target countries {profile.get('targetCountries')}, budget {profile.get('budget')}.",
        "Top matching programs:",
        build_program_context(recommendations)
    ]
    
    try:
        text = await generate_gemini_text("\n".join(prompt))
        # Find JSON in text
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group(0))
            return {**fallback, **parsed, "recommendations": recommendations}
        return {**fallback, "recommendations": recommendations, "source": "fallback"}
    except:
        return {**fallback, "recommendations": recommendations, "source": "fallback"}

@app.post("/api/ai/chat")
async def ai_chat(lang: str = "az", body: Dict[str, Any] = Body(...)):
    message = body.get("message", "")
    profile = body.get("profile", {})
    recommendations = get_recommended_programs(profile, 5, lang)
    
    recs_str = ", ".join([f"{p.get('host_university')} - {p.get('program_name')}" for p in recommendations])
    fallback = f"Sualına lokal data əsasında qısa cavab: profilinə ən yaxın proqramlar {recs_str}." if lang == "az" else f"Short answer based on local data: best matches for you are {recs_str}."
    
    prompt = [
        f"You are an AI education assistant for EduPath AZ. Response language: {lang}.",
        f"Respond in {lang} language.",
        "Stick strictly to the provided data context, do not hallucinate.",
        "Write a short, clear and practical response.",
        "IMPORTANT: Mark important points in **bold** format (e.g., **Germany**, **scholarship**).",
        f"User profile: GPA {profile.get('gpa')}, lang {profile.get('language')}, field {profile.get('field')}, target countries {profile.get('targetCountries')}, budget {profile.get('budget')}.",
        "Available program context:",
        build_program_context(recommendations),
        f"User message: {message}"
    ]
    
    try:
        text = await generate_gemini_text("\n".join(prompt))
        return {"answer": text or fallback, "source": "live"}
    except:
        return {"answer": fallback, "source": "fallback"}

@app.get("/api/ai/program-insights")
async def program_insights(lang: str = "az", q: str = None, degree: str = None, country: str = None, local_university: str = None):
    data = load_data(lang)
    filtered = apply_common_filters(data.get("affordable_eu_programs", []), q, degree, country, local_university)[:5]
    
    if not filtered:
        return {"summary": "Hazırda seçilən filtrlərə uyğun proqram tapılmadı." if lang == "az" else "No programs found for selected filters."}
        
    fallback_summary = f"{filtered[0].get('program_name')} və {filtered[0].get('host_university')} seçilən filtrə görə ən güclü görünür..." if lang == "az" else f"{filtered[0].get('program_name')} and {filtered[0].get('host_university')} seem the strongest based on your filters..."
    
    prompt = [
        f"You are a short program analyst for EduPath AZ. Language: {lang}.",
        f"Provide a 2-3 sentence summary in {lang}.",
        "Base it only on the provided program list.",
        "Top programs:",
        build_program_context(filtered)
    ]
    
    try:
        text = await generate_gemini_text("\n".join(prompt))
        return {"summary": text or fallback_summary, "source": "live"}
    except:
        return {"summary": fallback_summary, "source": "fallback"}

# Serve static files
@app.get("/{path:path}")
async def serve_static(request: Request, path: str):
    if not path or path == "/" or path == "index":
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
    
    # Remove trailing slash if exists
    path = path.rstrip("/")
    
    file_path = os.path.join(FRONTEND_DIR, path)
    
    # 1. Exact file match (e.g. css/style.css, js/main.js)
    if os.path.exists(file_path) and os.path.isfile(file_path):
        return FileResponse(file_path)
    
    # 2. Try with .html extension (e.g. /assistant -> assistant.html)
    html_path = file_path + ".html"
    if os.path.exists(html_path) and os.path.isfile(html_path):
        return FileResponse(html_path)
        
    # 3. SPA Fallback: if not found, serve index.html
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)
