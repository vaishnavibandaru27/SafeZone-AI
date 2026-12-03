"""Server-side revocation registry for Flask signed session cookies."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from flask import session
from backend.database import query_db


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def end_session():
    token = session.get('auth_token')
    if isinstance(token, str):
        query_db('DELETE FROM auth_sessions WHERE token_hash = %s', (_digest(token),), commit=True)
    session.clear()


def start_session(user_id):
    end_session()
    token = secrets.token_urlsafe(32)
    query_db('DELETE FROM auth_sessions WHERE expires_at <= %s', (_now().isoformat(sep=' ',timespec='seconds'),), commit=True)
    query_db('INSERT INTO auth_sessions (token_hash, user_id, expires_at) VALUES (%s,%s,%s)', (_digest(token), user_id, (_now()+timedelta(minutes=30)).isoformat(sep=' ',timespec='seconds')), commit=True)
    session.permanent = True
    session['user_id'] = user_id
    session['auth_token'] = token


def validate_session():
    if 'user_id' not in session:
        return
    token = session.get('auth_token')
    if not isinstance(token,str) or not query_db('SELECT user_id FROM auth_sessions WHERE token_hash = %s AND user_id = %s AND expires_at > %s', (_digest(token),session['user_id'],_now().isoformat(sep=' ',timespec='seconds')),one=True):
        session.clear()
