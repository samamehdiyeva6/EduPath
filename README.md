# 🎓 EduPath AZ

**EduPath AZ** - Azərbaycanlı tələbələr üçün xaricdə təhsil platforması. AI-destəkli universitet və təqaüd tövsiyələri.

![EduPath Logo](frontend/images/Logo.png)

## ✨ Features

- 🤖 **AI Assistant** - OpenRouter API ilə təbii dil danışığı (Claude/GPT-4)
- 🎓 **Universitet Tövsiyələri** - Profilinizə uyğun universitet və proqramlar
- 📊 **Uyğunluq Skoru** - Hər proqram üçün smart uyğunluq faizi
- 💬 **Chat History** - AI söhbətlərinizi saxlayın
- ⭐ **Favorites** - Sevdiyiniz proqramları qeyd edin
- 🔐 **User Authentication** - JWT-based login/register
- 🎙️ **Audio Transcription** - Səsli mesajları mətnə çevirin
- 🌍 **Multilingual** - Azərbaycan və İngilis dilləri

## 🚀 Tech Stack

### Backend
- **FastAPI** - Python async web framework
- **Supabase PostgreSQL** - Cloud database
- **OpenRouter AI** - Claude, GPT-4, Llama modelləri
- **JWT** - Authentication
- **PassLib** - Password hashing

### Frontend
- **Vanilla JavaScript** - No framework
- **TailwindCSS** - Utility-first CSS
- **Font Awesome** - Icons
- **Manrope** - Font family

### DevOps
- **Render** - Deployment
- **GitHub Actions** - Keep-alive ping
- **Supabase** - Database hosting

## 📁 Project Structure

```
EduPath/
├── backend/
│   ├── main_supabase.py      # Main FastAPI app (Supabase)
│   ├── main.py               # Legacy SQLite version
│   └── requirements.txt      # Python dependencies
├── frontend/
│   ├── index.html            # Landing page
│   ├── login.html            # Login page
│   ├── register.html         # Registration page
│   ├── assistant.html        # AI Assistant interface
│   ├── programs.html         # Program listings
│   ├── favorites.html        # User favorites
│   ├── chat-history.html     # Chat history
│   ├── css/style.css         # Main stylesheet
│   └── js/main.js            # Frontend logic
├── .env                      # Environment variables
├── supabase_schema.sql       # Database schema
└── README.md                 # This file
```

## 🛠️ Installation

### Prerequisites
- Python 3.12+
- Node.js (optional, for npm scripts)
- Supabase account

### 1. Clone Repository
```bash
git clone https://github.com/samamehdiyeva6/EduPath.git
cd EduPath
```

### 2. Install Dependencies
```bash
pip install -r backend/requirements_supabase.txt
```

### 3. Environment Variables
Create `.env` file:
```env
# Database
DATABASE_URL=postgresql://postgres:[password]@[project].supabase.co:6543/postgres?pgbouncer=true

# AI APIs
OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxxxxxx
OPENROUTER_MODEL=anthropic/claude-3.5-sonnet

# JWT
SECRET_KEY=your-secret-key-here
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# Server
PORT=3000
HOST=0.0.0.0
```

### 4. Database Setup
Run the schema in Supabase SQL Editor:
```sql
-- Run contents of supabase_schema.sql
```

### 5. Run Server
```bash
# Using npm
npm start

# Or directly
python backend/main_supabase.py
```

### 6. Open in Browser
```
http://127.0.0.1:3000
```

## 🔧 Configuration

### OpenRouter AI Setup
1. Go to [openrouter.ai/keys](https://openrouter.ai/keys)
2. Create API key
3. Add to `.env` as `OPENROUTER_API_KEY`

### Supabase Setup
1. Create project at [supabase.com](https://supabase.com)
2. Copy **Connection String** (port 6543)
3. Add to `.env` as `DATABASE_URL`
4. Run `supabase_schema.sql` in SQL Editor

## 🚀 Deployment

### Render.com
1. Connect GitHub repository
2. Set environment variables in Render dashboard
3. Deploy!

**Keep Alive (Prevent sleeping):**
Create `.github/workflows/keep-alive.yml`:
```yaml
name: Keep Alive
on:
  schedule:
    - cron: '*/10 * * * *'  # Every 10 minutes
jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - run: curl -s https://your-app.onrender.com/api/health
```

## 📊 Database Schema

### Tables
- `users` - User accounts
- `profiles` - User profiles (GPA, language, field, etc.)
- `chat_messages` - AI chat history
- `favorites` - User's favorite programs

### Match Score Calculation
```python
- Academic Fit: GPA vs program requirements
- Language Fit: User language vs program language
- Budget Fit: User budget vs tuition cost
- Overall: Weighted average of all factors
```

## 🎯 API Endpoints

### Authentication
- `POST /auth/register` - Register new user
- `POST /auth/login` - Login
- `GET /auth/me` - Get current user

### Programs
- `GET /api/programs` - List all programs
- `GET /api/programs/search` - Search programs
- `GET /api/programs/{id}` - Get program details

### AI
- `POST /api/ai/chat` - Chat with AI assistant
- `POST /api/ai/recommendations` - Get recommendations
- `POST /api/ai/transcribe` - Audio to text

### User
- `GET /api/chat-history` - Get chat history
- `GET /api/favorites` - Get favorites
- `POST /api/favorites` - Add to favorites
- `DELETE /api/favorites/{id}` - Remove favorite

## 📝 License

MIT License - feel free to use for educational purposes.

## 🙏 Credits

- Built for Azerbaijani students seeking education abroad
- AI powered by OpenRouter
- Database hosted on Supabase
- Icons by Font Awesome

---

**Made with ❤️ for Azerbaijani students**