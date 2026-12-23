import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import cli
import main
from src import app, limiter
from src.configman import config


class TestServer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.dict(config, {'path': tmp.name}),
                      mock.patch.dict(os.environ),
                      mock.patch.dict(app.config),
                      mock.patch('main.waitress.serve')):
            patch.start()
            self.addCleanup(patch.stop)
        config.pop('master_token', None)
        os.environ.pop('CRISPY_TOKEN', None)
        limiter.reset()
        self.addCleanup(limiter.reset)
        self.client = app.test_client()

    def search(self, token):
        return self.client.post('/users/search', json={},
                                headers={'Authorization': f'Bearer {token}'}).status_code

    def test_token_from_environment_is_accepted(self):
        os.environ['CRISPY_TOKEN'] = 'from-env'
        config['master_token'] = 'from-config'
        main.main()
        self.assertEqual(self.search('from-env'), 200)
        self.assertEqual(self.search('from-config'), 401)

    def test_token_from_config_is_accepted(self):
        config['master_token'] = 'from-config'
        main.main()
        self.assertEqual(self.search('from-config'), 200)

    def test_server_refuses_to_start_without_token(self):
        with self.assertRaisesRegex(SystemExit, 'CRISPY_TOKEN'):
            main.main()
        main.waitress.serve.assert_not_called()

    def test_no_built_in_token(self):
        app.config.pop('MASTER_TOKEN', None)
        self.assertEqual(self.search('DEFAULT_MASTER_TOKEN'), 401)

    def test_cli_explains_missing_token(self):
        with mock.patch.object(cli, 'MASTER_TOKEN', None), \
                mock.patch.object(sys, 'argv', ['cli.py', 'search', 'users', '{}']), \
                self.assertRaisesRegex(SystemExit, 'CRISPY_TOKEN'):
            cli.main()

    def test_rate_limit_is_enforced(self):
        limit = config['RequestsPerMinute']
        codes = [self.client.get('/').status_code for _ in range(limit + 1)]
        self.assertEqual(codes, [200] * limit + [429])


if __name__ == '__main__':
    unittest.main()
