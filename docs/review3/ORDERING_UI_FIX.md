# Ordering UI fix

## Defects / source
app/ordering.py checkout exposed shared invitation secret input + eye control. _finish_pending still requires session code in backend header; removing auth would be unsafe. New _activate_invitation, separate ?activate=1 page, POST-free GET /ordering/invitation in app/api.py. Normal checkout contains no code field. Missing activation yields useful warning; cart unchanged. Operator controls/token untouched.

Activation local URL after approved deployment: http://localhost:8502/?activate=1 . Use same browser/session then normal menu/cart. Never append the code itself to URL. Session is not a replacement for backend auth: every checkout still requires valid X-Foody-Demo-Code and idempotency key. No operator credential is copied into public frontend. Incorrect activation clears stored code; backend errors visible. Public activation/read throttling still enforced by existing middleware.

src/ui/ordering_styles.py now explicitly styles warning root/content/descendants, transparent nested backgrounds, full opacity and high-specificity text fill:
light bg#fff3cd/text#513b00;dark bg#3b2d12/text#ffe4a3. Unit tests verify both WCAGAA>=4.5. Lamp/theme/cart unchanged.

## Verification
AppTest covers hidden normal checkout input; source assertion covers full cart function, contrast tests pass; FastAPI TestClient proves missing/wrong code403,validactivationauthorized and unauthenticated trace403. Existing order/idempotency/status/review regressions retained. No real order/review created.

Actual browser pixel/mobile screenshots: NOT TESTED for new source. New source not deployed and accepted containers not recreated. Visual browser acceptance remains pending owner-approved image deployment. Component tests are not claimed as deployed browser evidence.
