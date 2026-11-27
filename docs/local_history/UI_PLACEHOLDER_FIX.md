# Review input placeholder fix

Date: 2026-11-26 (Asia/Saigon). **PASS — source-only string replacement.**

Changed `src/ui/cross_chat_view.py`:

- Before: `Hỏi về doanh thu, review và các khía cạnh khách hàng...`
- After: `Đặt câu hỏi về đánh giá và trải nghiệm khách hàng...`

This exact source string belongs to `render_cross_chat`, whose current heading is Cross Analysis, embedded in Business Intelligence. The separate `Ask Review AI` input in `app/app.py` has the different existing placeholder `Ví dụ: Khách hàng khen món nào nhiều nhất?`; that input was not changed. The source location differs from the screen description supplied in the request.

The chat key `canonical_cross_chat`, 2000-character limit, input handling, `/cross-analysis` routing and UI components remain unchanged. Only the placeholder was changed in this UI file; monitoring changes are separately documented.

Verification: AST regression checks the exact text, key and limit; focused offline tests passed. Python compilation and Ruff passed. **NOT TESTED:** rendered browser appearance. No UI image was rebuilt or deployed. Backend/Streamlit images do not bind-mount this source file; a future authorized source rebuild is required to use it in those containers. No accepted deployment was restarted.
