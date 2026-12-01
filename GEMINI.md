# Project Development Rules

## Specification-Driven Development (SDD / spec-kit)
Whenever the user uses the slash command `/spec` or `/spec <feature description>`:
1. Follow the **GitHub spec-kit** Specification-Driven Development (SDD) methodology defined in the `spec` skill.
2. Code serves specifications: Do not start writing code immediately.
3. Automatically organize the feature under `specs/<NNN>-<short-name>/`:
   - `spec.md`: User stories prioritized by P1 (MVP), P2..., Given/When/Then acceptance criteria, edge cases, functional requirements.
   - `plan.md`: Technical architecture, data models, affected files, interfaces.
   - `tasks.md`: Sequenced, testable implementation checklist with verification steps.
4. Present the specification to the user before executing the tasks.

## Đồng Bộ & Tự Động Đẩy Lên GitHub (Sync & Auto-Push to GitHub)
Để tối ưu khi có nhiều người cùng làm việc và đẩy code lên `origin/main`, luôn tuân thủ quy trình 2 bước sau cho mọi lần chỉnh sửa:

1. **Trước khi chỉnh sửa (Lấy source mới nhất):**
   - Luôn chạy `git pull --rebase origin main` trước khi bắt đầu đọc sâu hoặc sửa code (nếu đang có thay đổi local chưa commit, dùng `git pull --rebase --autostash origin main`).
   - Đảm bảo luôn làm việc trên nền code mới nhất từ GitHub để giảm thiểu xung đột (đặc biệt với file đơn lớn như `public/index.html`).

2. **Sau khi hoàn thành sửa đổi (Rebase & Auto-Push):**
   - `git add` và `git commit` ngay sau mỗi lần hoàn thành sửa đổi code, cân bằng gameplay hoặc thêm tính năng mới (không cần người dùng nhắc thủ công).
   - Chạy `git pull --rebase origin main` trước khi push để xếp commit mới lên trên cùng nếu có người khác vừa push trước đó. Nếu có conflict, giải quyết cẩn thận rồi `git rebase --continue`.
   - Cuối cùng chạy `git push origin main`.
