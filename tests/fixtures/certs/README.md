Certificates for `tests/test_certs.py`, made for these tests only. `server.key` is the key of a server that
runs inside a test on this computer; it protects nothing and is used nowhere else. `ca.pem` signed the others;
its own key was not kept. No test and no part of the app adds `ca.pem` to a list of trusted certificates outside
the test's own process.
