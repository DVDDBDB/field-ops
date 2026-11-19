#!/bin/bash
# Quick smoke test of Phase 1 backend
B=${B:-http://localhost:8001/api}
j() { python3 -c "import sys,json;d=json.load(sys.stdin);print($1)"; }
tok() { curl -s -X POST $B/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"$1\",\"password\":\"Demo@1234\"}" | j "d.get('token') or d"; }
SA=$(tok superadmin@acme-demo.in); AD=$(tok admin@acme-demo.in); SUP=$(tok sneha.patil@acme-demo.in); RMN=$(tok rm.north@acme-demo.in); FE=$(tok amit.kumar@acme-demo.in)
echo "SA dash:"; curl -s $B/dashboard -H "Authorization: Bearer $SA" | j "d['role_counts'], d['total_users'], [(r['name'],r['supervisor_count'],r['employee_count']) for r in d['regions']], d['unassigned']"
echo "SUP dash:"; curl -s $B/dashboard -H "Authorization: Bearer $SUP" | j "d['team_count'], [(t['name'],t['relation']) for t in d['team']]"
echo "RM north dash:"; curl -s $B/dashboard -H "Authorization: Bearer $RMN" | j "[(r['name'],r['supervisor_count'],r['employee_count']) for r in d['regions']]"
echo "RM north users:"; curl -s $B/users -H "Authorization: Bearer $RMN" | j "[u['name'] for u in d['items']]"
echo "FE users:"; curl -s $B/users -H "Authorization: Bearer $FE" | j "[u['name'] for u in d['items']]"
echo "FE dash:"; curl -s $B/dashboard -H "Authorization: Bearer $FE" | j "d['primary_supervisor']['name'], d['today']"
echo "tree:"; curl -s $B/org/tree -H "Authorization: Bearer $AD" | python3 -c "
import sys,json
d=json.load(sys.stdin)
def p(n,i=0):
  print('  '*i+n['name'],n['role'],n['team_count'],n['relation'])
  [p(c,i+1) for c in n['children']]
[p(r) for r in d['roots']]"
echo "audit as sup:"; curl -s -o /dev/null -w "%{http_code}\n" $B/audit -H "Authorization: Bearer $SUP"
echo "perms as admin:"; curl -s -o /dev/null -w "%{http_code}\n" $B/permissions -H "Authorization: Bearer $AD"
echo "openapi:"; curl -s -o /dev/null -w "%{http_code}\n" $B/openapi.json
