# EduPath AZ - Supabase PostgreSQL Setup Guide

This guide explains how to set up EduPath AZ with Supabase PostgreSQL database.

## 📋 Prerequisites

1. **Supabase Account** - Sign up at [supabase.com](https://supabase.com)
2. **Python 3.8+** installed
3. **Node.js** installed (for frontend)
4. **Gemini API Key** - Get from [Google AI Studio](https://aistudio.google.com/app/apikey)

---

## 🚀 Step-by-Step Setup

### Step 1: Create Supabase Project

1. Go to [supabase.com](https://supabase.com) and create a new project
2. Note down your project credentials:
   - Project URL
   - Database password (set during project creation)

### Step 2: Run SQL Schema

1. In your Supabase dashboard, go to **SQL Editor**
2. Create a **New Query**
3. Copy and paste the entire contents of `supabase_schema.sql`
4. Click **Run** to create all tables, indexes, and RLS policies

**Tables Created:**
- `users` - User accounts with hashed passwords
- `profiles` - Student profile information
- `chat_history` - AI chat conversation history
- `user_favorites` - Saved programs/scholarships

### Step 3: Configure Environment Variables

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` with your credentials:
   ```
   # Gemini AI API Key
   GEMINI_API_KEY=your_actual_gemini_api_key

   # Supabase Connection (replace [YOUR-PASSWORD] with actual password)
   DATABASE_URL="postgresql://postgres.qitpijcsfpfxntksoebj:YOUR_PASSWORD@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true"
   DIRECT_URL="postgresql://postgres.qitpijcsfpfxntksoebj:YOUR_PASSWORD@aws-1-ap-northeast-1.pooler.supabase.com:5432/postgres"
   ```

### Step 4: Install Python Dependencies

```bash
# Install Supabase backend dependencies
pip3 install -r backend/requirements_supabase.txt
```

### Step 5: Start the Backend

```bash
# Option 1: Using npm script
npm run supabase

# Option 2: Direct Python command
python3 backend/main_supabase.py
```

The server will start at `http://127.0.0.1:3000`

### Step 6: Verify Setup

Check if the backend is connected to Supabase:

```bash
curl http://127.0.0.1:3000/api/health
```

Expected response:
```json
{"status": "ok", "database": "supabase"}
```

---

## 📁 File Structure

```
EduPath-1/
├── backend/
│   ├── main.py                    # Original SQLite backend
│   ├── main_supabase.py           # NEW: Supabase PostgreSQL backend
│   ├── requirements.txt           # Original SQLite dependencies
│   └── requirements_supabase.txt  # NEW: Supabase dependencies
├── supabase_schema.sql            # SQL to run in Supabase
├── .env.example                   # Environment template
├── .env                           # Your actual credentials (gitignored)
└── SUPABASE_SETUP.md              # This guide
```

---

## 🔌 API Endpoints

### Authentication
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/auth/register` | POST | Create new account with profile |
| `/auth/login` | POST | Login and get JWT token |
| `/auth/me` | GET | Get current user profile |
| `/auth/profile` | POST | Update user profile |

### Programs & Data
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/programs` | GET | List affordable EU programs |
| `/api/scholarships` | GET | List government scholarships |
| `/api/erasmus` | GET | List Erasmus partnerships |
| `/api/detail` | GET | Get program details |
| `/api/home` | GET | Get homepage statistics |

### AI Assistant
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/ai/chat` | POST | Send message to AI assistant |
| `/api/ai/recommendations` | POST | Get AI program recommendations |
| `/api/ai/status` | GET | Check AI configuration |

### New: Chat History & Favorites
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/chat/history` | GET | Get user's chat history |
| `/api/chat/history` | POST | Save chat message |
| `/api/chat/history` | DELETE | Clear chat history |
| `/api/favorites` | GET | Get user's favorites |
| `/api/favorites` | POST | Add to favorites |
| `/api/favorites/{id}` | DELETE | Remove from favorites |

---

## 🔄 Migration from SQLite (Optional)

If you have existing users in `edupath.db` and want to migrate:

1. Export users from SQLite:
   ```bash
   sqlite3 edupath.db ".dump users" > users.sql
   sqlite3 edupath.db ".dump profiles" > profiles.sql
   ```

2. Manually insert into Supabase using the SQL Editor

---

## 🔒 Security Features

1. **Row Level Security (RLS)** - Users can only access their own data
2. **Password Hashing** - bcrypt/pbkdf2_sha256 encryption
3. **JWT Tokens** - Secure authentication with 1-week expiration
4. **Connection Pooling** - Via pgbouncer for efficient queries

---

## 🛠️ Troubleshooting

### Database Connection Error
```
Error: Database not available
```
- Check `DATABASE_URL` in `.env`
- Verify Supabase project is running
- Ensure password is URL-encoded if contains special characters

### SQL Schema Errors
- Make sure to run `supabase_schema.sql` in the SQL Editor first
- Check that all extensions are enabled

### Port Already in Use
```
Error: Address already in use
```
- Change `PORT` in `.env` to a different number (e.g., 3001)
- Or kill existing process: `lsof -ti:3000 | xargs kill -9`

---

## 📝 Next Steps

1. **Add Frontend Favorites UI** - Update `main.js` to use new `/api/favorites` endpoints
2. **Add Chat History UI** - Show previous conversations in assistant page
3. **Deploy to Production** - Use environment variables in hosting platform

---

## 💡 Tips

- Use **DIRECT_URL** for database migrations (port 5432)
- Use **DATABASE_URL** for application queries (port 6543 with pgbouncer)
- The Supabase free tier includes 500MB database storage
- Monitor database usage in Supabase dashboard
