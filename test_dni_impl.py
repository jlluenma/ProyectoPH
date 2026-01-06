import urllib.request
import json

def test_dni(dni, token):
    url = "https://apiperu.dev/api/dni"
    data = json.dumps({'dni': dni}).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {token}'
    })
    try:
        with urllib.request.urlopen(req) as response:
            return response.read().decode('utf-8')
    except Exception as e:
        return str(e)
