from django.conf import settings
from django.test import SimpleTestCase, override_settings


PRODUCTION_FRONTEND_ORIGIN = 'https://nleta-e-tender.vercel.app'


class ProductionCorsTests(SimpleTestCase):
    def test_production_frontend_is_allowed_for_cors_and_csrf(self):
        self.assertIn(PRODUCTION_FRONTEND_ORIGIN, settings.CORS_ALLOWED_ORIGINS)
        self.assertIn(PRODUCTION_FRONTEND_ORIGIN, settings.CSRF_TRUSTED_ORIGINS)
        self.assertTrue(settings.CORS_ALLOW_CREDENTIALS)

    def test_cors_middleware_precedes_common_middleware(self):
        self.assertLess(
            settings.MIDDLEWARE.index('corsheaders.middleware.CorsMiddleware'),
            settings.MIDDLEWARE.index('django.middleware.common.CommonMiddleware'),
        )

    def test_disallowed_origin_receives_no_cors_allow_origin_header(self):
        response = self.client.get(
            '/api/auth/csrf/',
            HTTP_ORIGIN='https://untrusted.example.test',
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Access-Control-Allow-Origin', response)

    def test_preflight_allows_credentials_and_requested_headers(self):
        response = self.client.options(
            '/api/public/tenders/?page=1',
            HTTP_ORIGIN=PRODUCTION_FRONTEND_ORIGIN,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS='content-type,x-csrftoken',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Access-Control-Allow-Origin'],
            PRODUCTION_FRONTEND_ORIGIN,
        )
        self.assertEqual(response['Access-Control-Allow-Credentials'], 'true')
        self.assertIn('GET', response['Access-Control-Allow-Methods'])
        self.assertIn('content-type', response['Access-Control-Allow-Headers'])
        self.assertIn('x-csrftoken', response['Access-Control-Allow-Headers'])

    @override_settings(CSRF_COOKIE_SECURE=True, CSRF_COOKIE_SAMESITE='None')
    def test_csrf_bootstrap_sets_secure_cross_site_cookie_attributes(self):
        response = self.client.get('/api/auth/csrf/')

        self.assertEqual(response.status_code, 200)
        csrf_cookie = response.cookies[settings.CSRF_COOKIE_NAME]
        self.assertTrue(csrf_cookie['secure'])
        self.assertEqual(csrf_cookie['samesite'], 'None')
