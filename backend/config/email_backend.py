import sys

from django.core.mail.backends.base import BaseEmailBackend


class ReadableConsoleEmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, stream=None):
        super().__init__(fail_silently=fail_silently)
        self.stream = stream or sys.stdout

    def send_messages(self, email_messages):
        sent_count = 0
        for message in email_messages:
            self.stream.write("----- Email -----\n")
            self.stream.write(f"Subject: {message.subject}\n")
            self.stream.write(f"To: {', '.join(message.to)}\n")
            self.stream.write(f"{message.body}\n")
            sent_count += 1
        return sent_count
