"""Read the project queue without claiming a ticket."""

import json
import re
import subprocess
import sys
from collections import Counter

REPO = 'top4ek/prince-vector06c'
ISSUES = '''issues(first:50, after:$cursor) {
  nodes { number state title url body milestone { title }
    assignees(first:1) { totalCount }
    labels(first:100) { totalCount nodes { name } }
    blockedBy(first:100) { totalCount nodes { number state repository { nameWithOwner } } }
  }
}'''
PULLS = '''pullRequests(first:100, states:OPEN, after:$cursor) {
  nodes { number closingIssuesReferences(first:100) {
    totalCount nodes { number repository { nameWithOwner } }
  } }
}'''
EXCLUDED = {'tracking', 'umbrella', 'gate', 'manual gate', 'in progress', 'in-progress', 'status: in progress'}


def request(query, cursor):
    args = ['gh', 'api', 'graphql', '-f', 'query=' + query]
    if cursor:
        args.extend(['-f', 'cursor=' + cursor])
    return json.loads(subprocess.check_output(args))


def pages(connection, fetch):
    name = connection.split('(')[0]
    query = '''query($cursor:String) { repository(owner:"top4ek", name:"prince-vector06c") {
    ''' + connection[:-1] + ' totalCount pageInfo { hasNextPage endCursor } } } }'
    cursor = None
    seen = set()
    while True:
        result = fetch(query, cursor)
        if result.get('errors'):
            raise ValueError(result['errors'])
        page = result['data']['repository'][name]
        for item in page['nodes']:
            if item['number'] in seen:
                raise ValueError(f'Duplicate {name} page entry')
            seen.add(item['number'])
            yield item
        if not page['pageInfo']['hasNextPage']:
            if len(seen) != page['totalCount']:
                raise ValueError(f'Incomplete {name} list')
            return
        cursor = page['pageInfo']['endCursor']
        if not cursor or not page['nodes']:
            raise ValueError(f'Incomplete {name} page')


def nodes(connection):
    if len(connection['nodes']) != connection['totalCount']:
        raise ValueError('Incomplete GitHub relationship data')
    return connection['nodes']


def dependencies(body):
    sections = re.split(r'(?im)^#{1,6}[ \t]+dependencies:?[ \t\r]*$', body)
    refs = set()
    for section in sections[1:]:
        text = re.split(r'(?m)^#{1,6}\s+', section)[0].strip()
        if text.lower() in ('none', 'none.'):
            continue
        for line in text.splitlines() or ['']:
            if not line.strip() and text:
                continue
            numbers = re.findall(r'(?<![\w/])#(\d+)\b', line)
            if not numbers or re.search(r'[\w/]#\d|/issues/', line):
                raise ValueError(f'Unresolved dependency: {line!r}')
            refs.update(map(int, numbers))
    return refs


def rank(issue, labels):
    milestone = (issue['milestone'] or {}).get('title', '')
    match = re.match(r'M(\d+)\b', milestone)
    priorities = [int(m[1]) for label in labels
                  if (m := re.fullmatch(r'(?:priority:\s*)?p(\d+)', label))]
    return (int(match[1]) if match else sys.maxsize, min(priorities, default=sys.maxsize), issue['number'])


def select(fetch=request):
    states = {}
    issues = {}
    for issue in pages(ISSUES, fetch):
        number = issue['number']
        states[number] = issue['state']
        if issue['state'] == 'OPEN':
            issues[number] = issue
        elif issue['state'] != 'CLOSED':
            raise ValueError(f'Unknown state for #{number}')
    closing = {i['number'] for pr in pages(PULLS, fetch)
               for i in nodes(pr['closingIssuesReferences']) if i['repository']['nameWithOwner'] == REPO}
    skipped = Counter()
    ready = []
    for number, issue in issues.items():
        labels = {label['name'].lower() for label in nodes(issue['labels'])}
        if labels & EXCLUDED or issue['assignees']['totalCount'] or number in closing:
            skipped['excluded or already taken'] += 1
            continue
        deps = dependencies(issue['body'])
        for dep in nodes(issue['blockedBy']):
            if dep['repository']['nameWithOwner'] != REPO or dep['state'] != states.get(dep['number']):
                raise ValueError(f'Unresolved native blocker for #{number}')
            deps.add(dep['number'])
        if deps - states.keys():
            raise ValueError(f'Unknown dependency for #{number}: {deps - states.keys()}')
        if deps & issues.keys():
            skipped['blocked'] += 1
            continue
        ready.append((rank(issue, labels), issue, deps))
    if not ready:
        return 'No actionable issue: ' + (', '.join(f'{v} {k}' for k, v in skipped.items()) or 'no open issues')
    _, issue, deps = min(ready)
    evidence = ', '.join(f'#{n} closed' for n in sorted(deps)) or 'no dependencies'
    return f"#{issue['number']} {issue['title']}\n{issue['url']}\nReady: {evidence}; unassigned, no closing PR."


if __name__ == '__main__':
    try:
        print(select())
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'Cannot verify queue: {error}')
