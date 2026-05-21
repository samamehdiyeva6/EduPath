-- =====================================================
-- EduPath AZ - Supabase PostgreSQL Schema
-- Run this in Supabase SQL Editor
-- =====================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =====================================================
-- USERS TABLE
-- Stores user accounts (passwords are hashed)
-- =====================================================
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index on email for faster lookups
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- =====================================================
-- PROFILES TABLE
-- Stores student profile information
-- =====================================================
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    gpa DECIMAL(4,2),
    language VARCHAR(100),
    field VARCHAR(200),
    target_countries TEXT,
    budget VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index on user_id for faster joins
CREATE INDEX IF NOT EXISTS idx_profiles_user_id ON profiles(user_id);

-- =====================================================
-- CHAT HISTORY TABLE
-- Stores chat conversations with the AI assistant
-- =====================================================
CREATE TABLE IF NOT EXISTS chat_history (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    response TEXT,
    source VARCHAR(50) DEFAULT 'live', -- 'live' or 'fallback'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_history_user_id ON chat_history(user_id);
CREATE INDEX IF NOT EXISTS idx_chat_history_created_at ON chat_history(created_at);

-- =====================================================
-- USER FAVORITES TABLE
-- Stores user's saved programs/scholarships
-- =====================================================
CREATE TABLE IF NOT EXISTS user_favorites (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    item_id VARCHAR(100) NOT NULL,
    item_type VARCHAR(50) NOT NULL, -- 'program', 'scholarship', 'erasmus'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(user_id, item_id)
);

CREATE INDEX IF NOT EXISTS idx_user_favorites_user_id ON user_favorites(user_id);
CREATE INDEX IF NOT EXISTS idx_user_favorites_item_id ON user_favorites(item_id);

-- =====================================================
-- Row Level Security (RLS) Policies
-- These ensure users can only access their own data
-- =====================================================

-- Enable RLS on all tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_favorites ENABLE ROW LEVEL SECURITY;

-- Users can only read their own user record
CREATE POLICY "Users can view own record" ON users
    FOR SELECT USING (auth.uid()::text = email OR current_setting('app.current_user_id', true)::int = id);

-- Users can only update their own record
CREATE POLICY "Users can update own record" ON users
    FOR UPDATE USING (current_setting('app.current_user_id', true)::int = id);

-- Profile policies
CREATE POLICY "Users can view own profile" ON profiles
    FOR SELECT USING (current_setting('app.current_user_id', true)::int = user_id);

CREATE POLICY "Users can insert own profile" ON profiles
    FOR INSERT WITH CHECK (current_setting('app.current_user_id', true)::int = user_id);

CREATE POLICY "Users can update own profile" ON profiles
    FOR UPDATE USING (current_setting('app.current_user_id', true)::int = user_id);

-- Chat history policies
CREATE POLICY "Users can view own chat history" ON chat_history
    FOR SELECT USING (current_setting('app.current_user_id', true)::int = user_id);

CREATE POLICY "Users can insert own chat" ON chat_history
    FOR INSERT WITH CHECK (current_setting('app.current_user_id', true)::int = user_id);

CREATE POLICY "Users can delete own chat history" ON chat_history
    FOR DELETE USING (current_setting('app.current_user_id', true)::int = user_id);

-- Favorites policies
CREATE POLICY "Users can view own favorites" ON user_favorites
    FOR SELECT USING (current_setting('app.current_user_id', true)::int = user_id);

CREATE POLICY "Users can insert own favorites" ON user_favorites
    FOR INSERT WITH CHECK (current_setting('app.current_user_id', true)::int = user_id);

CREATE POLICY "Users can delete own favorites" ON user_favorites
    FOR DELETE USING (current_setting('app.current_user_id', true)::int = user_id);

-- =====================================================
-- Functions for auto-updating timestamps
-- =====================================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Create triggers for auto-updating updated_at
DROP TRIGGER IF EXISTS update_users_updated_at ON users;
CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_profiles_updated_at ON profiles;
CREATE TRIGGER update_profiles_updated_at
    BEFORE UPDATE ON profiles
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- =====================================================
-- Function to set current user ID for RLS
-- =====================================================
CREATE OR REPLACE FUNCTION set_current_user_id(user_id INTEGER)
RETURNS VOID AS $$
BEGIN
    PERFORM set_config('app.current_user_id', user_id::text, false);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- =====================================================
-- Views for easier data access
-- =====================================================

-- View: User with profile
CREATE OR REPLACE VIEW user_profiles AS
SELECT 
    u.id,
    u.email,
    u.created_at,
    p.gpa,
    p.language,
    p.field,
    p.target_countries,
    p.budget
FROM users u
LEFT JOIN profiles p ON u.id = p.user_id;

-- =====================================================
-- Sample data (optional - remove in production)
-- =====================================================

-- Uncomment to add test user (password: test123)
-- Note: Use proper bcrypt hash in production
-- INSERT INTO users (email, hashed_password) 
-- VALUES ('test@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.VTtYA.qGZvKG6G');

-- =====================================================
-- GRANT PERMISSIONS (if using specific database roles)
-- =====================================================
-- Grant all permissions to authenticated users
-- GRANT ALL ON users, profiles, chat_history, user_favorites TO authenticated;
-- GRANT USAGE, SELECT ON SEQUENCE users_id_seq, chat_history_id_seq, user_favorites_id_seq TO authenticated;
