"""Send only the explicitly requested status; never print the private topic."""
from pathlib import Path
import urllib.request,json,sys,datetime
root=Path(__file__).resolve().parent
key,message=sys.argv[1:]
record=dict(task=key,message=message,utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
try:
 url=(Path.cwd()/'runs/notifications/subscription.txt').read_text().strip()
 req=urllib.request.Request(url,data=message.encode(),headers={'Title':'Hospital RIS research'})
 with urllib.request.urlopen(req,timeout=10) as response:
  data=json.load(response);record.update(http_status=response.status,accepted=bool(data.get('id')),notification_id=data.get('id'))
except Exception as error:
 record.update(accepted=False,error_type=type(error).__name__)
with (root/f'notification-{key}.json').open('x') as f:json.dump(record,f,indent=2)
print(json.dumps(record))
