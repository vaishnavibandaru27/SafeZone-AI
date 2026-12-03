"""Run after backup and schema creation. Prompts for secrets; never prints them."""
import getpass
from backend.database import query_db
from backend.utils.security import hash_password, is_valid_email

def main():
    email=input('Existing or new administrator email: ').strip().lower()
    if not is_valid_email(email) or len(email)>150: raise SystemExit('Invalid email')
    password=getpass.getpass('New administrator password (12–128 characters): ')
    if not 12<=len(password)<=128 or password!=getpass.getpass('Confirm password: '): raise SystemExit('Invalid password or confirmation')
    existing=query_db('SELECT user_id FROM users WHERE email = %s',(email,),one=True)
    if existing:
        query_db('UPDATE users SET password_hash = %s, role = %s WHERE user_id = %s',(hash_password(password),'admin',existing['user_id']),commit=True)
        query_db('DELETE FROM auth_sessions WHERE user_id = %s',(existing['user_id'],),commit=True)
    else:
        query_db('INSERT INTO users (name,email,password_hash,role) VALUES (%s,%s,%s,%s)',('Administrator',email,hash_password(password),'admin'),commit=True)
    print('Administrator provisioned. Review and rotate all existing demo credentials before exposure.')
if __name__=='__main__': main()
