import re

pattern = re.compile(r"\b(what(\'?s|\s+is)\s+(open|running|active|currently\s+open)|which\s+(app|window|application))\b", re.I)

test_cases = [
    'what is integration of x',
    'what is open',
    'what is the integration of x',
    'what is running',
]

for text in test_cases:
    match = pattern.search(text.lower())
    result = "MATCH" if match else "NO MATCH"
    print(f'{text:40} -> {result}')
    if match:
        print(f'  Matched text: "{match.group()}"')
