import unittest

from tools.next_issue import REPO, select


def connection(*items):
    return dict(totalCount=len(items), nodes=items)


def ref(n, state='OPEN'):
    return dict(number=n, state=state, repository=dict(nameWithOwner=REPO))


def ticket(n, body='', labels=(), milestone='M0', assigned=False, blockers=(), state='OPEN'):
    return dict(number=n, title=f'Task {n}', url=f'https://example.org/{n}', body=body,
                labels=connection(*(dict(name=name) for name in labels)), state=state,
                milestone=dict(title=milestone), assignees=dict(totalCount=int(assigned)),
                blockedBy=connection(*blockers))


def queue(issues, closing=()):
    pulls = [dict(number=100 + n, closingIssuesReferences=connection(ref(n))) for n in closing]

    def fetch(query, cursor):
        name, rows = ('pullRequests', pulls) if 'pullRequests(' in query else ('issues', issues)
        start = int(cursor or 0)
        page = dict(nodes=rows[start:start + 1], totalCount=len(rows),
                    pageInfo=dict(hasNextPage=start + 1 < len(rows), endCursor=str(start + 1)))
        return {'data': {'repository': {name: page}}}

    return fetch


class QueueTests(unittest.TestCase):
    def test_later_pages_and_closing_prs(self):
        result = select(queue([ticket(1), ticket(2), ticket(3)], closing=[1, 2]))
        self.assertIn('#3 Task 3\nhttps://example.org/3', result)

    def test_dependencies_and_incidental_mentions(self):
        issues = [ticket(1, blockers=[ref(4)]), ticket(2, '### Dependencies\n#4'),
                  ticket(3, 'See #1\n### Dependencies\n#5, #5\n### Notes\n#2', blockers=[ref(5, 'CLOSED')]),
                  ticket(4), ticket(5, state='CLOSED')]
        result = select(queue(issues))
        self.assertTrue(result.startswith('#3 '))
        self.assertEqual(result.count('#5 closed'), 1)

    def test_rank_is_independent_of_api_order(self):
        issues = [ticket(1, milestone='M10', labels=['P0']), ticket(2, milestone='M2'),
                  ticket(3, milestone='M2', labels=['priority: P1']), ticket(4, milestone='M2', labels=['P1'])]
        for order in (issues, issues[::-1]):
            self.assertTrue(select(queue(order)).startswith('#3 '))

    def test_exclusions_and_cycles(self):
        issues = [ticket(1, labels=['tracking']), ticket(2, labels=['gate']), ticket(3, assigned=True),
                  ticket(4, labels=['in progress']), ticket(5, '### Dependencies\n#6'),
                  ticket(6, blockers=[ref(5)])]
        self.assertIn('4 excluded or already taken, 2 blocked', select(queue(issues)))
        self.assertIn('no open issues', select(queue([])))

    def test_incomplete_data_never_returns_a_candidate(self):
        truncated = ticket(2)
        truncated['blockedBy']['totalCount'] = 1
        for bad in (truncated, ticket(2, '### Dependencies\n#99'), ticket(2, '### Dependencies\nunknown')):
            with self.assertRaises(ValueError):
                select(queue([ticket(1), bad]))
        with self.assertRaises(ValueError):
            select(lambda *_: {'errors': ['rate limited']})
