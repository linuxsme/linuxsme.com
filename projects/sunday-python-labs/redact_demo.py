import re
PATTERNS = [
    re.compile(r'(?i)(authorization:\s*bearer\s+)[^\s]+'),
    re.compile(r'(?i)((?:api[_-]?key|password|token)\s*[=:]\s*)[^\s,;]+'),
]
def redact(text):
    for pattern in PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + '[REDACTED]', text)
    return text
if __name__ == '__main__':
    example = 'Authorization: Bearer demo-secret\npassword=demo-pass\nservice timeout'
    print(redact(example))
