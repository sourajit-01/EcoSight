"""Local persistence for private accounts, revocable sessions and job ownership."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from time import time
from uuid import uuid4

RUNTIME=Path(os.environ.get("ECOSIGHT_RUNTIME", "runtime"))
DB=RUNTIME/"ecosight.sqlite3"
SESSION_TTL=7*24*60*60


@contextmanager
def connection():
    RUNTIME.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(DB,timeout=12)
    conn.row_factory=sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    with connection() as conn:
        conn.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, key BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id), expires REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id), state TEXT NOT NULL,
                created REAL NOT NULL, message TEXT, result TEXT
            );
            CREATE INDEX IF NOT EXISTS jobs_owner ON jobs(user_id,created);
        """)


def password_key(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=1,maxmem=64*1024**2,dklen=32)


def account(email,password,create):
    email=email.strip().casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email) or not 12<=len(password)<=128:
        raise ValueError("Enter a valid email and a password of 12–128 characters")
    if create:
        salt=secrets.token_bytes(24)
        key=password_key(password,salt)
        try:
            with connection() as conn:
                conn.execute("INSERT INTO accounts VALUES (?,?,?,?)",(uuid4().hex,email,salt,key))
        except sqlite3.IntegrityError as error:
            raise ValueError("An account already exists for this email") from error
    with connection() as conn:
        row=conn.execute("SELECT * FROM accounts WHERE email=?",(email,)).fetchone()
        candidate=password_key(password,row["salt"] if row else b"ecosight-invalid-session")
        if row is None or not secrets.compare_digest(candidate,row["key"]):
            return None
        token=secrets.token_urlsafe(36)
        conn.execute("DELETE FROM sessions WHERE expires <= ?",(time(),))
        conn.execute("INSERT INTO sessions VALUES (?,?,?)", (hashlib.sha256(token.encode()).hexdigest(),row["id"],time()+SESSION_TTL))
        return (token,email)


def read_session(token):
    if not token or len(token)>100:
        return None
    with connection() as conn:
        return conn.execute("""SELECT accounts.id,accounts.email FROM accounts JOIN sessions
                            ON accounts.id=sessions.user_id WHERE token_hash=? AND expires>?""",
                            (hashlib.sha256(token.encode()).hexdigest(),time())).fetchone()


def revoke(token):
    if token:
        with connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?",(hashlib.sha256(token.encode()).hexdigest(),))


def create_job(user):
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        recent, total, pending=conn.execute("""SELECT sum(created>?),count(*),
                        sum(CASE WHEN state IN ('queued','running') THEN 1 ELSE 0 END) FROM jobs WHERE user_id=?""",
                        (time()-3600,user)).fetchone()
        global_pending=conn.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0]
        if (recent or 0)>=3 or (pending or 0)>=1 or global_pending>=12 or total>=20:
            raise ValueError("Analysis quota reached. Finish a running job or delete an older result.")
        job=uuid4().hex
        conn.execute("INSERT INTO jobs VALUES (?,?,?,?,NULL,NULL)",(job,user,"queued",time()))
        return job


def update_job(job,state,message=None,result=None):
    with connection() as conn:
        conn.execute("UPDATE jobs SET state=?,message=?,result=? WHERE id=?",
                     (state,message,json.dumps(result,allow_nan=False) if result is not None else None,job))


def get_job(job,user):
    with connection() as conn:
        row=conn.execute("SELECT id,state,message,result FROM jobs WHERE id=? AND user_id=?",(job,user)).fetchone()
    return dict(row,result=json.loads(row["result"]) if row["result"] else None) if row else None


def list_jobs(user):
    with connection() as conn:
        rows=conn.execute("SELECT id,state,created,message,result FROM jobs WHERE user_id=? ORDER BY created DESC LIMIT 20",
                          (user,)).fetchall()
    return [dict(row,result=json.loads(row["result"]) if row["result"] else None) for row in rows]


def delete_job(job,user):
    with connection() as conn:
        return conn.execute("DELETE FROM jobs WHERE id=? AND user_id=? AND state NOT IN ('queued','running')",(job,user)).rowcount==1
