import os
import requests
from django.core.mail.backends.base import BaseEmailBackend
from django.conf import settings

class ResendEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        if not email_messages:
            return 0
            
        api_key = os.environ.get('RESEND_API')
        if not api_key:
            return 0
            
        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }
        
        sent = 0
        for msg in email_messages:
            from_email = msg.from_email or settings.DEFAULT_FROM_EMAIL
            payload = {
                "from": from_email,
                "to": list(msg.to),
                "subject": msg.subject,
                "html": msg.body,
                "text": msg.body
            }
            try:
                res = requests.post('https://api.resend.com/emails', headers=headers, json=payload, timeout=10)
                if res.status_code in [200, 201]:
                    sent += 1
                else:
                    print(f"Resend API Error: {res.status_code} {res.text}")
            except Exception as e:
                print(f"Resend Exception: {str(e)}")
                if not self.fail_silently:
                    raise
        return sent
