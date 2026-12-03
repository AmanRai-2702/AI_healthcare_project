"""Create a doctor through a trusted local operator; never public registration."""
import argparse
from getpass import getpass
from pathlib import Path
import os
import sys

root=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser()
parser.add_argument('--offline',action='store_true')
args=parser.parse_args()
if args.offline:
    os.environ['DATABASE_URL']='sqlite:///' + (root/'.demo-private/demo.db').as_posix()
sys.path.insert(0,str(root/'backend'))
from sqlalchemy import select
from pydantic import TypeAdapter,EmailStr
from app.db.session import SessionLocal
from app.models import User,Doctor
from app.core.security import hash_password

email=str(TypeAdapter(EmailStr).validate_python(input('Doctor email: ').strip()))
password=getpass('Doctor password (minimum 8 characters): ')
if len(password)<8 or len(password)>128:
    raise SystemExit('Password must contain 8 to 128 characters.')
if password!=getpass('Confirm password: '):
    raise SystemExit('Passwords do not match.')
with SessionLocal() as db:
    if db.scalar(select(User.id).where(User.email==email)):
        raise SystemExit('Account already exists; no role or password was changed.')
    user=User(email=email,password_hash=hash_password(password),role='doctor')
    db.add(user)
    db.flush()
    db.add(Doctor(user_id=user.id))
    db.commit()
print('Doctor account created. Sign in using the portal.')
