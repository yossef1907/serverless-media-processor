# Screenshots — note

No screenshots exist in this folder yet.

The application has **not been deployed** (no AWS credentials were available in
this environment — see `PROJECT_STATUS.md`), so there is no live application,
no CloudWatch dashboard, and no load-test run to screenshot. Screenshots must
only be added after deployment, following `tests/integration/INTEGRATION_CHECKLIST.md`:

- Landing page and dashboard (public CloudFront URL, HTTPS)
- Registration / login
- Upload Center with a completed job
- Jobs page and Media Library with processed outputs
- CloudWatch dashboard (`<stack>-monitoring-dev`)
- Both alarms and the alarm test (corrupt `.jpg` upload)
- Locust load-test summary

Do not add fabricated, mocked-up or stock screenshots here.
