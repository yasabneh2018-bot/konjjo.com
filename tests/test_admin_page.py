import unittest
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.responses import FileResponse, RedirectResponse
from app.main import STATIC_DIR, admin_login_page, app, redirect_admin_login_page


class AdminLoginPageTests(unittest.TestCase):
    def test_admin_login_path_serves_the_existing_login_shell_without_caching(self):
        paths = {
            route.path
            for route in app.routes
            if isinstance(route, APIRoute) and "GET" in route.methods
        }
        response = admin_login_page()

        self.assertIn("/ladmin", paths)
        self.assertIn("/ladmin/", paths)
        self.assertIsInstance(response, FileResponse)
        self.assertEqual(Path(response.path), STATIC_DIR / "index.html")
        self.assertTrue(Path(response.path).is_file())
        self.assertEqual(response.headers.get("cache-control"), "no-store")
        page = Path(response.path).read_text()
        self.assertNotIn('id="adminMiniAppLaunch"', page)
        self.assertNotIn("startapp=admin", page)
        self.assertIn('id="adminTelegramLoginWidget"', page)

    def test_trailing_slash_redirects_to_canonical_admin_login_path(self):
        response = redirect_admin_login_page()

        self.assertIsInstance(response, RedirectResponse)
        self.assertEqual(response.status_code, 308)
        self.assertEqual(response.headers.get("location"), "/ladmin")


if __name__ == "__main__":
    unittest.main()
