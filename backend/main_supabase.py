"""
EduPath AZ Backend - Supabase PostgreSQL Version
Replaces SQLite with Supabase PostgreSQL database
"""

import os
import json
import re
import datetime
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, Body, Depends, status, File, UploadFile
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from dotenv import load_dotenv
import httpx
import asyncpg
from passlib.context import CryptContext
from jose import JWTError, jwt

# Load environment variables
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

PORT = int(os.getenv("PORT", 3000))
HOST = os.getenv("HOST", "0.0.0.0")
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")
DATA_PATH = os.path.join(ROOT_DIR, "data.json")
DATA_EN_PATH = os.path.join(ROOT_DIR, "data_en.json")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
GEMINI_MODEL_CANDIDATES = list(dict.fromkeys([GEMINI_MODEL, "gemini-2.0-flash", "gemini-1.5-flash"]))

# OpenRouter Configuration
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "anthropic/claude-3-haiku")
OPENROUTER_ENABLED = bool(OPENROUTER_API_KEY)

# Security settings
SECRET_KEY = os.getenv("SECRET_KEY", "edupath-az-secret-key-12345")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 1 week

# Supabase PostgreSQL connection
DATABASE_URL = os.getenv("DATABASE_URL", "")
DIRECT_URL = os.getenv("DIRECT_URL", DATABASE_URL)

# Global connection pool
_db_pool: Optional[asyncpg.Pool] = None

def parse_supabase_url(url: str) -> dict:
    """Parse Supabase PostgreSQL URL into connection parameters"""
    # Remove postgresql:// prefix
    if url.startswith("postgresql://"):
        url = url[13:]
    elif url.startswith("postgres://"):
        url = url[11:]
    
    # Parse user:password@host:port/database?params
    # Format: postgres.user:password@host:port/database?pgbouncer=true
    match = re.match(r"([^:]+):([^@]+)@([^:]+):(\d+)/([^?]+)(\?.*)?", url)
    if not match:
        raise ValueError(f"Invalid database URL format")
    
    user_with_project = match.group(1)  # postgres.qitpijcsfpfxntksoebj
    password = match.group(2)
    host = match.group(3)
    port = int(match.group(4))
    database = match.group(5)
    
    # Extract username (before the dot) and project ref (after the dot)
    if "." in user_with_project:
        user, project_ref = user_with_project.split(".", 1)
    else:
        user = user_with_project
        project_ref = None
    
    return {
        "host": host,
        "port": port,
        "user": user_with_project,  # Use full user.project format for Supabase
        "password": password,
        "database": database,
    }

async def init_db_pool():
    """Initialize the database connection pool"""
    global _db_pool
    if not DATABASE_URL:
        print("WARNING: DATABASE_URL not set. Database features will be disabled.")
        return None
    
    try:
        # Parse the URL for asyncpg
        conn_params = parse_supabase_url(DATABASE_URL)
        print(f"Connecting to: {conn_params['host']}:{conn_params['port']}/{conn_params['database']}")
        
        _db_pool = await asyncpg.create_pool(
            host=conn_params["host"],
            port=conn_params["port"],
            user=conn_params["user"],
            password=conn_params["password"],
            database=conn_params["database"],
            min_size=1,
            max_size=10,
            command_timeout=60,
            ssl="require",  # Supabase requires SSL
            statement_cache_size=0  # Required for pgbouncer compatibility
        )
        print("Database pool initialized successfully")
        return _db_pool
    except Exception as e:
        print(f"ERROR: Failed to connect to database: {e}")
        print("Database features will be disabled")
        _db_pool = None
        return None

async def close_db_pool():
    """Close the database connection pool"""
    global _db_pool
    if _db_pool:
        await _db_pool.close()
        _db_pool = None
        print("Database pool closed")

async def get_db() -> asyncpg.Connection:
    """Get a database connection from the pool"""
    global _db_pool
    if not _db_pool:
        # Return a mock connection that will fail gracefully
        raise HTTPException(status_code=503, detail="Database not available. Please check your DATABASE_URL configuration.")
    async with _db_pool.acquire() as conn:
        yield conn

# Pydantic Models
class RegisterSchema(BaseModel):
    email: str
    password: str
    gpa: Optional[float] = None
    language: Optional[str] = None
    field: Optional[str] = None
    targetCountries: Optional[str] = None
    budget: Optional[str] = None

class LoginSchema(BaseModel):
    username: str
    password: str

class ProfileUpdateSchema(BaseModel):
    gpa: Optional[float] = None
    language: Optional[str] = None
    field: Optional[str] = None
    targetCountries: Optional[str] = None
    budget: Optional[str] = None

# Security
pwd_context = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.datetime.utcnow() + datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user_optional(request: Request, conn: asyncpg.Connection = Depends(get_db)) -> Optional[Dict]:
    """Get current user if token is valid, otherwise None"""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    
    token = auth_header.split(" ")[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            return None
        
        # Query user from database
        row = await conn.fetchrow("SELECT id, email FROM users WHERE email = $1", email)
        if row:
            return {"id": row["id"], "email": row["email"]}
        return None
    except JWTError:
        return None

async def get_current_user(token: str = Depends(oauth2_scheme), conn: asyncpg.Connection = Depends(get_db)) -> Dict:
    """Get current user or raise 401"""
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
    
    row = await conn.fetchrow("SELECT id, email FROM users WHERE email = $1", email)
    if row is None:
        raise credentials_exception
    
    return {"id": row["id"], "email": row["email"]}

# FastAPI App with lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db_pool()
    yield
    # Shutdown
    await close_db_pool()

app = FastAPI(title="EduPath AZ API - Supabase", lifespan=lifespan)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    print(f"DEBUG: Request {request.method} {request.url.path}")
    response = await call_next(request)
    print(f"DEBUG: Response status {response.status_code}")
    return response

last_ai_error = None

# ===================== HELPERS =====================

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

async def get_scoring_profile(current_user: Optional[Dict], q: str = None, degree: str = None, country: str = None, max_tuition: str = None, conn: asyncpg.Connection = None) -> Dict[str, Any]:
    """Get scoring profile from database or guest profile"""
    # Priority 1: Logged in User Profile
    if current_user and conn:
        row = await conn.fetchrow(
            "SELECT gpa, language, field, target_countries, budget FROM profiles WHERE user_id = $1",
            current_user["id"]
        )
        if row:
            return {
                "gpa": row["gpa"],
                "field": row["field"],
                "targetCountries": row["target_countries"],
                "budget": row["budget"],
                "language": row["language"],
                "is_guest": False
            }

    # Priority 2: Guest Profile based on Filters
    return {
        "gpa": None,
        "field": q if q else None,
        "targetCountries": country if country else None,
        "budget": max_tuition if max_tuition else None,
        "language": None,
        "degree_preference": degree if degree else None,
        "is_guest": True
    }

def calculate_detailed_scores(program: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, int]:
    # 1. Academic Fit (Field + GPA) - Max 100
    acad = 40  # Base
    p_field = normalize_text(profile.get("field", ""))
    r_field = normalize_text(program.get("field_of_study", ""))
    if p_field and r_field:
        if p_field in r_field or r_field in p_field: acad += 40
        elif any(word in r_field for word in p_field.split() if len(word) > 3): acad += 15
    
    p_gpa = profile.get("gpa")
    if p_gpa:
        try:
            val = float(p_gpa)
            if val >= 90: acad += 20
            elif val >= 80: acad += 10
        except: pass
    elif profile.get("is_guest"):
        acad += 10  # Guest bonus for matching degree type
        
    # 2. Language Fit - Max 100
    lang_score = 60  # Base
    p_lang = normalize_text(profile.get("language", ""))
    r_req = normalize_text(program.get("requirements", {}).get("language", ""))
    if p_lang and r_req:
        if any(x in p_lang for x in ["ielts", "toefl"]): lang_score += 20
        if "7" in p_lang or "8" in p_lang: lang_score += 15
    elif not r_req:
        lang_score += 20  # No requirement is good match
        
    # 3. Budget Fit - Max 100
    budget_score = 50  # Base
    try:
        p_budget = parse_budget(profile.get("budget"))
        r_tuition = extract_tuition_amount(program.get("financial_coverage"))
        if r_tuition <= p_budget: budget_score += 50
        elif r_tuition <= p_budget * 1.2: budget_score += 20
    except:
        if profile.get("budget"): budget_score += 25
        else: budget_score += 10  # Default for guest

    return {
        "academic": min(100, acad),
        "language": min(100, lang_score),
        "budget": min(100, budget_score)
    }

def calculate_match_score(program: Dict[str, Any], profile: Dict[str, Any]) -> int:
    scores = calculate_detailed_scores(program, profile)
    
    # Weighted average
    total = (scores["academic"] * 0.65) + (scores["language"] * 0.20) + (scores["budget"] * 0.15)
    
    # Add variety [0-5%]
    variety = (hash(program.get("id", "")) % 6)
    return int(min(98, max(30, total + variety)))

def get_recommended_programs(profile: Dict[str, Any], limit: int = 5, lang: str = "az"):
    records = get_all_records(lang)
    scored_records = []
    for r in records:
        r_copy = r.copy()
        r_copy["match_score"] = calculate_match_score(r, profile)
        scored_records.append(r_copy)
        
    scored_records.sort(key=lambda x: x["match_score"], reverse=True)
    return scored_records[:limit]

def build_program_context(programs: List[Dict[str, Any]]) -> str:
    lines = []
    for i, p in enumerate(programs):
        line = f"{i+1}. {p.get('program_name')} | {p.get('host_university')} | {p.get('degree')} | {p.get('field_of_study')} | {p.get('financial_coverage')} | {p.get('deadline')} | Lang: {p.get('requirements', {}).get('language', 'None')} | GPA: {p.get('requirements', {}).get('min_gpa', 'None')}"
        lines.append(line)
    return "\n".join(lines)

async def generate_gemini_text(prompt: str) -> Optional[str]:
    """
    Call Gemini API to generate text.
    Returns:
        - str: Generated text on success
        - None: If API key is not configured
    Raises:
        HTTPException: If API call fails (rate limit, auth error, etc.)
    """
    if not GEMINI_API_KEY:
        print("DEBUG: Gemini API Key not found")
        return None
    
    last_error = None
    async with httpx.AsyncClient(timeout=30.0) as client:
        for model_name in GEMINI_MODEL_CANDIDATES:
            try:
                print(f"DEBUG: Calling Gemini API ({model_name})...")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.7,
                        "topP": 0.8,
                        "topK": 40,
                        "maxOutputTokens": 2048,
                    }
                }
                response = await client.post(url, json=payload)
                
                if response.status_code == 200:
                    data = response.json()
                    text = data['candidates'][0]['content']['parts'][0]['text']
                    print(f"DEBUG: Gemini API ({model_name}) success - got {len(text)} chars")
                    return text
                elif response.status_code == 429:
                    error_msg = "API rate limit exceeded. Please wait a moment and try again."
                    print(f"DEBUG: Gemini API ({model_name}) rate limited (429)")
                    raise HTTPException(status_code=429, detail=error_msg)
                elif response.status_code == 400:
                    error_msg = f"API request error (400): {response.text[:200]}"
                    print(f"DEBUG: Gemini API ({model_name}) bad request: {response.text[:200]}")
                    raise HTTPException(status_code=400, detail=error_msg)
                else:
                    print(f"DEBUG: Gemini API ({model_name}) failed: {response.status_code}")
                    last_error = f"{response.status_code}: {response.text[:200]}"
            except HTTPException:
                raise
            except Exception as e:
                print(f"DEBUG: Gemini API ({model_name}) error: {str(e)}")
                last_error = str(e)
    
    # All models failed
    error_msg = f"All Gemini models failed. Last error: {last_error}"
    print(f"DEBUG: {error_msg}")
    raise HTTPException(status_code=503, detail=error_msg)


async def generate_openrouter_text(prompt: str, model: str = None) -> Optional[str]:
    """
    Call OpenRouter API to generate text.
    OpenRouter provides access to multiple AI models: GPT-4, Claude, Llama, etc.
    """
    if not OPENROUTER_API_KEY:
        return None
    
    model_name = model or OPENROUTER_MODEL
    
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "http://127.0.0.1:3000",  # Required by OpenRouter
                    "X-Title": "EduPath AZ"  # Optional site name
                },
                json={
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": "You are EduPath AI - a helpful education assistant for students in Azerbaijan. Be friendly, practical, and encouraging."},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.7,
                    "max_tokens": 2048
                }
            )
            
            if response.status_code == 200:
                data = response.json()
                text = data['choices'][0]['message']['content']
                return text
            else:
                return None
    except Exception:
        return None


async def generate_ai_text(prompt: str, lang: str = "az") -> Optional[str]:
    """
    Unified AI text generation - tries OpenRouter first, then Gemini.
    Returns None if neither works.
    """
    # Try OpenRouter first (if configured)
    if OPENROUTER_ENABLED:
        text = await generate_openrouter_text(prompt)
        if text:
            return text
        print("DEBUG: OpenRouter failed, trying Gemini...")
    
    # Fallback to Gemini
    if GEMINI_API_KEY:
        try:
            return await generate_gemini_text(prompt)
        except HTTPException:
            # Gemini failed - don't propagate, let local response handle it
            pass
    
    return None


# ===================== AUTH ENDPOINTS =====================

@app.post("/auth/register")
async def register(data: RegisterSchema, conn: asyncpg.Connection = Depends(get_db)):
    # Normalize email to lowercase
    email = data.email.lower().strip()
    print(f"DEBUG: Registration attempt for: {email}")
    try:
        # Check if email exists
        existing = await conn.fetchrow("SELECT id FROM users WHERE email = $1", email)
        if existing:
            raise HTTPException(status_code=400, detail="Bu email artıq qeydiyyatdan keçib.")
        
        # Hash password
        hashed_password = get_password_hash(data.password)
        
        # Insert user
        user_id = await conn.fetchval(
            "INSERT INTO users (email, hashed_password) VALUES ($1, $2) RETURNING id",
            email, hashed_password
        )
        
        # Insert profile
        await conn.execute(
            """INSERT INTO profiles (user_id, gpa, language, field, target_countries, budget) 
               VALUES ($1, $2, $3, $4, $5, $6)""",
            user_id, data.gpa, data.language, data.field, data.targetCountries, data.budget
        )
        
        print(f"DEBUG: User {email} registered successfully with ID {user_id}")
        access_token = create_access_token(data={"sub": email})
        return {"status": "ok", "access_token": access_token}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"DEBUG: Registration error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Sistem xətası: {str(e)}")

@app.post("/auth/login")
async def login(form_data: OAuth2PasswordRequestForm = Depends(), conn: asyncpg.Connection = Depends(get_db)):
    print(f"DEBUG: Login attempt - username: {form_data.username}")
    
    # Normalize email to lowercase
    email = form_data.username.lower().strip()
    print(f"DEBUG: Looking up email: {email}")
    
    # Get user by email
    row = await conn.fetchrow("SELECT id, email, hashed_password FROM users WHERE email = $1", email)
    
    if not row:
        print(f"DEBUG: User not found: {email}")
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    print(f"DEBUG: User found, stored hash: {row['hashed_password'][:30]}...")
    print(f"DEBUG: Checking password (length: {len(form_data.password)})")
    password_valid = verify_password(form_data.password, row["hashed_password"])
    print(f"DEBUG: Password valid: {password_valid}")
    if not password_valid:
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    
    access_token = create_access_token(data={"sub": row["email"]})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/auth/me")
async def get_me(current_user: Dict = Depends(get_current_user), conn: asyncpg.Connection = Depends(get_db)):
    # Get profile
    row = await conn.fetchrow(
        "SELECT gpa, language, field, target_countries, budget FROM profiles WHERE user_id = $1",
        current_user["id"]
    )
    
    return {
        "email": current_user["email"],
        "profile": {
            "gpa": row["gpa"] if row else None,
            "language": row["language"] if row else None,
            "field": row["field"] if row else None,
            "targetCountries": row["target_countries"] if row else None,
            "budget": row["budget"] if row else None
        } if row else None
    }

@app.post("/auth/profile")
async def update_profile(
    data: ProfileUpdateSchema,
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db)
):
    # Check if profile exists
    existing = await conn.fetchrow("SELECT user_id FROM profiles WHERE user_id = $1", current_user["id"])
    
    if existing:
        # Update
        await conn.execute(
            """UPDATE profiles 
               SET gpa = COALESCE($1, gpa),
                   language = COALESCE($2, language),
                   field = COALESCE($3, field),
                   target_countries = COALESCE($4, target_countries),
                   budget = COALESCE($5, budget),
                   updated_at = NOW()
               WHERE user_id = $6""",
            data.gpa, data.language, data.field, data.targetCountries, data.budget, current_user["id"]
        )
    else:
        # Insert
        await conn.execute(
            """INSERT INTO profiles (user_id, gpa, language, field, target_countries, budget) 
               VALUES ($1, $2, $3, $4, $5, $6)""",
            current_user["id"], data.gpa, data.language, data.field, data.targetCountries, data.budget
        )
    
    return {"status": "ok"}

# ===================== API ENDPOINTS =====================

@app.get("/api/health")
async def health():
    return {"status": "ok", "database": "supabase"}

@app.get("/api/ai/status")
async def ai_status():
    return {
        "configured": bool(GEMINI_API_KEY or OPENROUTER_API_KEY),
        "provider": "openrouter" if OPENROUTER_ENABLED else ("gemini" if GEMINI_API_KEY else None),
        "model": OPENROUTER_MODEL if OPENROUTER_ENABLED else GEMINI_MODEL,
        "geminiConfigured": bool(GEMINI_API_KEY),
        "openrouterConfigured": OPENROUTER_ENABLED,
        "lastError": last_ai_error
    }

@app.get("/api/data")
async def get_data(lang: str = "az"):
    return load_data(lang)

@app.get("/api/home")
async def get_home(lang: str = "az"):
    return build_home_stats(load_data(lang))

def add_match_scores_to_list(items: List[Dict[str, Any]], scoring_profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    for item in items:
        item["match_score"] = calculate_match_score(item, scoring_profile)
    return items

@app.get("/api/scholarships")
async def get_scholarships(
    lang: str = "az", 
    q: str = None, 
    degree: str = None, 
    country: str = None, 
    local_university: str = None, 
    current_user: Optional[Dict] = Depends(get_current_user_optional),
    conn: asyncpg.Connection = Depends(get_db)
):
    data = load_data(lang)
    filtered = apply_common_filters(data.get("government_scholarships", []), q, degree, country, local_university)
    scoring_profile = await get_scoring_profile(current_user, q, degree, country, conn=conn)
    return add_match_scores_to_list(filtered, scoring_profile)

@app.get("/api/erasmus")
async def get_erasmus(
    lang: str = "az", 
    q: str = None, 
    degree: str = None, 
    country: str = None, 
    local_university: str = None, 
    current_user: Optional[Dict] = Depends(get_current_user_optional),
    conn: asyncpg.Connection = Depends(get_db)
):
    data = load_data(lang)
    filtered = apply_common_filters(data.get("erasmus_partnerships", []), q, degree, country, local_university)
    scoring_profile = await get_scoring_profile(current_user, q, degree, country, conn=conn)
    return add_match_scores_to_list(filtered, scoring_profile)

@app.get("/api/programs")
async def get_programs(
    lang: str = "az", 
    q: str = None, 
    degree: str = None, 
    country: str = None, 
    local_university: str = None, 
    max_tuition: int = None, 
    current_user: Optional[Dict] = Depends(get_current_user_optional),
    conn: asyncpg.Connection = Depends(get_db)
):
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
        filtered = final_filtered
    
    scoring_profile = await get_scoring_profile(current_user, q, degree, country, str(max_tuition) if max_tuition else None, conn=conn)
    return add_match_scores_to_list(filtered, scoring_profile)

@app.get("/api/detail")
async def get_detail(
    id: str, 
    lang: str = "az", 
    q: str = None, 
    degree: str = None, 
    country: str = None, 
    max_tuition: str = None, 
    current_user: Optional[Dict] = Depends(get_current_user_optional),
    conn: asyncpg.Connection = Depends(get_db)
):
    if lang not in ["az", "en"]:
        lang = "az"
    
    record = get_record_by_id(id, lang)
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
        
    scoring_profile = await get_scoring_profile(current_user, q, degree, country, max_tuition, conn=conn)
    match_score = calculate_match_score(record, scoring_profile)
    sub_scores = calculate_detailed_scores(record, scoring_profile)
    
    return {
        "item": record,
        "type": get_collection_by_id(id),
        "match_score": match_score,
        "sub_scores": sub_scores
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
        'Respond in JSON format: {"summary":"...","advice":"...","checklist":["..."],"recommended_ids":["..."]}',
        f"Profile: GPA {profile.get('gpa')}, lang {profile.get('language')}, field {profile.get('field')}, target countries {profile.get('targetCountries')}, budget {profile.get('budget')}.",
        "Top matching programs:",
        build_program_context(recommendations)
    ]
    
    try:
        text = await generate_gemini_text("\n".join(prompt))
        if text is None:
            # API key not configured - use fallback
            return {**fallback, "recommendations": recommendations, "source": "fallback"}
        
        # API success - try to parse JSON
        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group(0))
                return {**fallback, **parsed, "recommendations": recommendations, "source": "live"}
            except json.JSONDecodeError:
                print(f"DEBUG: JSON parse error, using text as summary")
                return {**fallback, "summary": text, "recommendations": recommendations, "source": "live"}
        
        # No JSON found, use text as summary
        return {**fallback, "summary": text, "recommendations": recommendations, "source": "live"}
    except HTTPException:
        # API error - propagate to user
        raise
    except Exception as e:
        print(f"DEBUG: Unexpected error in ai_recommendations: {e}")
        return {**fallback, "recommendations": recommendations, "source": "fallback"}

def build_smart_local_response(message: str, profile: Dict[str, Any], recommendations: List[Dict], lang: str) -> str:
    """Build intelligent local response without API - handles greetings, questions, recommendations"""
    msg_lower = message.lower().strip()
    
    # ===== SALAMLAR / GREETINGS =====
    greetings_az = ["salam", "hey", "hi", "hello", "sagol", "səlam", "assalam", "günaydın", "sabahınız xeyir"]
    greetings_en = ["hi", "hello", "hey", "good morning", "good afternoon", "good evening"]
    
    if any(g in msg_lower for g in greetings_az + greetings_en):
        if lang == "az":
            return f"Salam! Mən **EduPath AI Köməkçisi**əm. Sizə xaricdə təhsil, təqaüdlər və Erasmus proqramları ilə bağlı kömək edə bilərəm.\n\nProfilinizə görə: **{profile.get('field', 'Kompüter Elmləri')}** sahəsində **{profile.get('targetCountries', 'Almaniya')}** üzrə proqramlar tapa bilərəm. Nə ilə maraqlanırsınız?"
        else:
            return f"Hello! I'm **EduPath AI Assistant**. I can help you with studying abroad, scholarships, and Erasmus programs.\n\nBased on your profile: I can find programs in **{profile.get('field', 'Computer Science')}** in **{profile.get('targetCountries', 'Germany')}**. What are you interested in?"
    
    # ===== NECƏSƏN / HOW ARE YOU =====
    how_are_you = ["necəsən", "necesen", "nətərsən", "netersen", "how are you", "how're you", "what's up", "sup", "naber"]
    if any(h in msg_lower for h in how_are_you):
        if lang == "az":
            return "Yaxşıyam, təşəkkürlər! Siz necəsiz? Mən sizə xaricdə təhsil, universitet seçimi, təqaüdlər və ya viza prosesi ilə bağlı kömək edə bilərəm. Nə haqda danışmaq istəyirsiniz?"
        else:
            return "I'm doing well, thanks! How are you? I can help you with studying abroad, university selection, scholarships, or visa processes. What would you like to talk about?"
    
    # ===== TƏŞƏKKÜR / THANKS =====
    thanks = ["təşəkkür", "təşekkür", "sağ ol", "sagol", "thank", "thanks"]
    if any(t in msg_lower for t in thanks):
        if lang == "az":
            return "Rica edirəm! Əlavə suallarınız varsa, buyurun soruşun. Sizə uyğun proqramları seçməkdə kömək etməyə hazıram."
        else:
            return "You're welcome! Feel free to ask more questions. I'm ready to help you choose suitable programs."
    
    # ===== VİZA / VISA =====
    visa_keywords = ["viza", "visa", "schengen", "şengen", "shenghen"]
    if any(v in msg_lower for v in visa_keywords):
        if lang == "az":
            return "**Tələbə Vizası üçün Sənədlər:**\n\n1. **Qəbul məktubu** (Letter of Acceptance)\n2. **Motivasiya məktubu** (Statement of Purpose)\n3. **Bank çıxarışı** (minimum 8-10,000 EUR)\n4. **Sığorta** (Health Insurance)\n5. **Yaşayış yeri təsdiqi**\n6. **Pasport** (6+ ay etibarlılıq)\n\nErasmus proqramları üçün viza proseduru sadələşdirilmişdir. Hədəf ölkənizə görə dəqiq siyahı verə bilərəm."
        else:
            return "**Student Visa Required Documents:**\n\n1. **Letter of Acceptance**\n2. **Statement of Purpose**\n3. **Bank Statement** (min 8-10,000 EUR)\n4. **Health Insurance**\n5. **Accommodation Proof**\n6. **Passport** (6+ months validity)\n\nErasmus programs have simplified visa procedures."
    
    # ===== ERASMUS =====
    erasmus_keywords = ["erasmus", "mübadilə", "exchange", "mobility"]
    if any(e in msg_lower for e in erasmus_keywords):
        if lang == "az":
            return "**Erasmus+ Mübadilə Proqramı:**\n\n• **Kimlər üçün:** Bakalavr və magistr tələbələri\n• **Müddət:** 3-12 ay\n• **Təqaüd:** 400-600 EUR/ay + səyahət dəstəyi\n• **Dil tələbi:** B1-B2 səviyyəsi\n• **GPA tələbi:** 70+ ümumiyyətlə kifayətdir\n\nProfilinizə uyğun Erasmus tərəfdaş universitetlər:\n" + "\n".join([f"• {r.get('host_university', '').split(',')[0]}" for r in recommendations[:3] if 'erasmus' in r.get('id', '')])
        else:
            return "**Erasmus+ Exchange Program:**\n\n• **Who:** Bachelor and Master students\n• **Duration:** 3-12 months\n• **Grant:** 400-600 EUR/month + travel support\n• **Language:** B1-B2 level\n• **GPA:** 70+ generally sufficient"
    
    # ===== PULSUZ / FREE =====
    free_keywords = ["pulsuz", "ödənişsiz", "free", "scholarship", "təqaüd", "teqaud", "grant", "waiver"]
    if any(f in msg_lower for f in free_keywords):
        free_programs = [r for r in recommendations if any(x in str(r.get('financial_coverage', '')).lower() for x in ['ödənişsiz', 'pulsuz', 'waiver', 'free'])]
        if free_programs:
            recs = "\n".join([f"• **{r.get('host_university', '').split(',')[0]}** - {r.get('program_name', '')}" for r in free_programs[:3]])
            if lang == "az":
                return f"**Pulsuz/Aşağı Ödənişli Proqramlar:**\n\nProfilinizə uyğun tapılanlar:\n{recs}\n\n**Dövlət Təqaüdləri:**\n• **Dövlət Proqramı** (Azərbaycan hökuməti)\n• **Chevening** (Böyük Britaniya)\n• **DAAD** (Almaniya)\n• **Campus France** (Fransa)\n\nHansı ölkə üzrə daha ətraflı məlumat istəyirsiniz?"
            else:
                return f"**Free/Low-Cost Programs:**\n\nMatching your profile:\n{recs}"
    
    # ===== ÜMUMİ MƏLUMAT / GENERAL INFO =====
    general_keywords = ["necə", "how", "proses", "process", "müraciət", "apply", "qayda", "steps", "addim", "mərhələ"]
    if any(g in msg_lower for g in general_keywords):
        if lang == "az":
            return "**Xaricdə Təhsil - Addımlar:**\n\n1️⃣ **Proqram seçimi** (3-5 universitet)\n2️⃣ **Sənədlərin hazırlanması** (CV, motivasiya, transkript)\n3️⃣ **Dil sertifikatı** (IELTS/TOEFL - sizdə {profile.get('language', 'IELTS 7.0')})\n4️⃣ **Online müraciət** (universitet portalı)\n5️⃣ **Təqaüd müraciəti** (əlavə sənədlər)\n6️⃣ **Viza alınması** (qəbul məktubu ilə)\n\nProfiliniz: GPA {profile.get('gpa', '85')} + {profile.get('language', 'IELTS 7.0')} - bu çox yaxşı göstəricidir! Hər hansı addım haqda ətraflı soruşun."
        else:
            return f"**Study Abroad - Steps:**\n\n1️⃣ **Choose Programs** (3-5 universities)\n2️⃣ **Prepare Documents** (CV, motivation letter, transcript)\n3️⃣ **Language Certificate** ({profile.get('language', 'IELTS 7.0')})\n4️⃣ **Apply Online**\n5️⃣ **Apply for Scholarships**\n6️⃣ **Get Visa**\n\nYour profile: GPA {profile.get('gpa', '85')} + {profile.get('language', 'IELTS 7.0')} - very good!"
    
    # ===== ÖLKƏ / COUNTRY =====
    country_keywords = ["ölkə", "country", "hara", "where", "almaniya", "germany", "holland", "netherlands", "italiya", "italy", "fransa", "france"]
    if any(c in msg_lower for c in country_keywords):
        if lang == "az":
            return f"**{profile.get('targetCountries', 'Almaniya')} üzrə Tövsiyələr:**\n\nProfilinizə görə (GPA {profile.get('gpa', '85')}, {profile.get('language', 'IELTS 7.0')}):\n\n• **Almaniya:** Ödənişsiz təhsil + semester contribution (250-350 EUR). DAAD təqaüdləri mövcuddur.\n• **Hollandiya:** İngilis dilində proqmlar çoxdur. Holland Scholarship mövcuddur.\n• **İtaliya:** Aşağı ödənişli proqramlar (1000-4000 EUR/il).\n\nHansı ölkə üzrə daha ətraflı analiz istəyirsiniz?"
        else:
            return f"**Recommendations for {profile.get('targetCountries', 'Germany')}:**\n\nBased on your profile (GPA {profile.get('gpa', '85')}, {profile.get('language', 'IELTS 7.0')}):\n\n• **Germany:** Free tuition + semester fee. DAAD scholarships available.\n• **Netherlands:** Many English programs. Holland Scholarship available.\n• **Italy:** Low-cost programs (1000-4000 EUR/year)."
    
    # ===== DEFAULT - PROQRAM TÖVSİYƏSİ =====
    # Əgər heç biri uyğun gəlmədisə, profilə uyğun proqramları göstər
    if recommendations:
        recs = "\n".join([f"• **{r.get('host_university', '').split(',')[0]}** - {r.get('program_name', '')} ({r.get('match_score', 0)}% uyğunluq)" for r in recommendations[:3]])
        if lang == "az":
            return f"Salam! Sizin profilinizə (GPA {profile.get('gpa', '85')}, {profile.get('language', 'IELTS 7.0')}, {profile.get('field', 'Kompüter Elmləri')}) uyğun ən yaxşı proqramlar:\n\n{recs}\n\nBu proqramlar haqda ətraflı məlumat, sənəd siyahısı və ya viza prosesi haqda soruşa bilərsiniz."
        else:
            return f"Hello! Based on your profile (GPA {profile.get('gpa', '85')}, {profile.get('language', 'IELTS 7.0')}, {profile.get('field', 'Computer Science')}), here are the best matching programs:\n\n{recs}\n\nAsk me about details, documents, or visa process!"
    
    # Ən son fallback
    return fallback


@app.post("/api/ai/chat")
async def ai_chat(lang: str = "az", body: Dict[str, Any] = Body(...)):
    message = body.get("message", "")
    profile = body.get("profile", {})
    recommendations = get_recommended_programs(profile, 5, lang)
    
    # DƏRHAL AI sorğu göndər - lokal fallback yalnız AI uğursuz olarsa
    # Bu normal AI chatbot kimi işləməsi üçün vacibdir
    
    prompt = f"""You are EduPath AI - a friendly, conversational AI assistant for students in Azerbaijan who want to study abroad.

IMPORTANT: Respond NATURALLY like a human friend, NOT like a search engine or database.

User Message: {message}

User Profile:
- Field: {profile.get('field', 'Not specified')}
- Target Countries: {profile.get('targetCountries', 'Not specified')}
- Language Level: {profile.get('language', 'Not specified')}
- GPA: {profile.get('gpa', 'Not specified')}
- Budget: {profile.get('budget', 'Not specified')} EUR

Context (use naturally if relevant, don't force it):
{build_program_context(recommendations[:3])}

Instructions:
1. Respond in {lang.upper()} language
2. Be CONVERSATIONAL and FRIENDLY - like chatting with a helpful friend
3. If user says "salam/necəsən", just greet back normally (don't list programs!)
4. If user asks about specific topics (visa, erasmus, etc.), give helpful info
5. Use **bold** for important points
6. Keep it natural and warm - NOT robotic or database-like
7. Ask follow-up questions to keep conversation flowing

Respond naturally:"""
    
    # Əvvəlcə AI API-ni sınayaq
    text = await generate_ai_text(prompt, lang)
    
    if text and len(text) > 10:
        # AI uğurlu cavab verdi
        return {"answer": text, "source": "openrouter" if OPENROUTER_ENABLED else "gemini"}
    
    # AI uğursuz oldu - çox sadə, minimum lokal cavab
    # Bu vəziyyət çox nadirdir (hər iki API down olanda)
    msg_lower = message.lower().strip()
    
    # Ən sadə fallback - təkcə salam və təşəkkür
    if any(w in msg_lower for w in ["salam", "hey", "hi"]):
        return {"answer": "Salam! 👋 Mən sizin AI köməkçinizəm. Xaricdə təhsil haqda nə soruşmaq istəyirsiniz?", "source": "local"}
    
    if any(w in msg_lower for w in ["təşəkkür", "sağ ol", "thank"]):
        return {"answer": "Rica edirəm! 😊 Başqa sualınız varsa buyurun.", "source": "local"}
    
    # Digər hallarda - sadəcə AI xətası mesajı
    return {"answer": "AI xidməti hazırda mövcud deyil. Zəhmət olmasa bir az sonra yenidən sınayın.", "source": "offline"}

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
        if text is None:
            # API key not configured - use fallback
            return {"summary": fallback_summary, "source": "fallback"}
        # API success - return generated text
        return {"summary": text, "source": "live"}
    except HTTPException:
        # API error - propagate to user
        raise
    except Exception as e:
        print(f"DEBUG: Unexpected error in program_insights: {e}")
        return {"summary": fallback_summary, "source": "fallback"}


# ===================== AUDIO TRANSCRIPTION =====================

@app.post("/api/ai/transcribe")
async def transcribe_audio(file: UploadFile = File(...), lang: str = "az"):
    """
    Transcribe audio using OpenRouter audio API.
    Supports speech-to-text for voice messages.
    """
    if not OPENROUTER_ENABLED:
        raise HTTPException(status_code=503, detail="OpenRouter not configured. Please add OPENROUTER_API_KEY to .env")
    
    # Validate file type
    valid_types = ["audio/wav", "audio/mpeg", "audio/mp3", "audio/webm", "audio/ogg", "audio/x-m4a"]
    if file.content_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid audio format. Supported: wav, mp3, webm, ogg, m4a")
    
    # Validate file size (max 25MB)
    content = await file.read()
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio file too large. Max 25MB.")
    
    # Convert to base64
    import base64
    base64_audio = base64.b64encode(content).decode("utf-8")
    
    # Map file extension to format
    format_map = {
        "audio/wav": "wav",
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "audio/webm": "webm",
        "audio/ogg": "ogg",
        "audio/x-m4a": "m4a"
    }
    audio_format = format_map.get(file.content_type, "wav")
    
    try:
        print(f"DEBUG: Transcribing audio ({audio_format}, {len(content)} bytes)...")
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/audio/transcriptions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "http://127.0.0.1:3000",
                    "X-Title": "EduPath AZ"
                },
                json={
                    "model": "qwen/qwen3-asr-flash-2026-02-10",
                    "input_audio": {
                        "data": base64_audio,
                        "format": audio_format
                    }
                }
            )
            
            if response.status_code == 200:
                result = response.json()
                text = result.get("text", "")
                print(f"DEBUG: Transcription success: {text[:100]}...")
                return {"text": text, "source": "openrouter"}
            else:
                error_msg = f"Transcription failed: {response.status_code}"
                print(f"DEBUG: {error_msg} - {response.text[:200]}")
                raise HTTPException(status_code=502, detail=error_msg)
                
    except Exception as e:
        print(f"DEBUG: Transcription error: {e}")
        raise HTTPException(status_code=503, detail=f"Transcription service error: {str(e)}")


# ===================== CHAT HISTORY ENDPOINTS =====================

@app.get("/api/chat/history")
async def get_chat_history(
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
    limit: int = 50
):
    """Get user's chat history"""
    rows = await conn.fetch(
        "SELECT id, message, response, source, created_at FROM chat_history WHERE user_id = $1 ORDER BY created_at DESC LIMIT $2",
        current_user["id"], limit
    )
    return [
        {
            "id": row["id"],
            "message": row["message"],
            "response": row["response"],
            "source": row["source"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None
        }
        for row in rows
    ]

@app.post("/api/chat/history")
async def save_chat_message(
    message: str = Body(...),
    response: str = Body(...),
    source: str = Body("live"),
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db)
):
    """Save a chat message"""
    await conn.execute(
        "INSERT INTO chat_history (user_id, message, response, source) VALUES ($1, $2, $3, $4)",
        current_user["id"], message, response, source
    )
    return {"status": "ok"}

@app.delete("/api/chat/history")
async def clear_chat_history(
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db)
):
    """Clear user's chat history"""
    await conn.execute("DELETE FROM chat_history WHERE user_id = $1", current_user["id"])
    return {"status": "ok"}

# ===================== FAVORITES ENDPOINTS =====================

@app.get("/api/favorites")
async def get_favorites(
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db)
):
    """Get user's favorite programs/scholarships"""
    rows = await conn.fetch(
        "SELECT item_id, item_type, created_at FROM user_favorites WHERE user_id = $1 ORDER BY created_at DESC",
        current_user["id"]
    )
    return [
        {
            "item_id": row["item_id"],
            "item_type": row["item_type"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None
        }
        for row in rows
    ]

@app.post("/api/favorites")
async def add_favorite(
    item_id: str = Body(...),
    item_type: str = Body(...),
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db)
):
    """Add item to favorites"""
    try:
        await conn.execute(
            "INSERT INTO user_favorites (user_id, item_id, item_type) VALUES ($1, $2, $3)",
            current_user["id"], item_id, item_type
        )
        return {"status": "ok"}
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Item already in favorites")

@app.delete("/api/favorites/{item_id}")
async def remove_favorite(
    item_id: str,
    current_user: Dict = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db)
):
    """Remove item from favorites"""
    await conn.execute(
        "DELETE FROM user_favorites WHERE user_id = $1 AND item_id = $2",
        current_user["id"], item_id
    )
    return {"status": "ok"}

# ===================== STATIC FILES =====================

@app.get("/{path:path}")
async def serve_static(request: Request, path: str):
    print(f"DEBUG: Static request for path: {path}")
    if not path or path == "/" or path == "index":
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
    
    path = path.rstrip("/")
    file_path = os.path.join(FRONTEND_DIR, path)
    
    if os.path.exists(file_path) and os.path.isfile(file_path):
        return FileResponse(file_path)
    
    html_path = file_path + ".html"
    if os.path.exists(html_path) and os.path.isfile(html_path):
        return FileResponse(html_path)
        
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)
