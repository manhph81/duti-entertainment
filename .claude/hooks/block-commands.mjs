#!/usr/bin/env node
// PreToolUse hook (matcher: Bash) — chặn tất định các lệnh nguy hiểm.
// Tạo bởi skill /harness. Khớp mẫu cấm: ghi log + thoát mã 2 kèm lý do (stderr). Không khớp: thoát mã 0.
// Log mặc định: .claude/hooks/block-commands.log (đổi bằng biến môi trường BLOCK_COMMANDS_LOG khi chạy thử).
import { appendFileSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const LOG =
    process.env.BLOCK_COMMANDS_LOG || join(dirname(fileURLToPath(import.meta.url)), 'block-commands.log');

// ---- DANH SÁCH MẪU CẤM: sửa / thêm theo dự án ở đây ----
const RULES = [
    // Chỉ khớp khi tên lệnh đứng ở vị trí lệnh (đầu dòng, sau ; & | ( ` $( hoặc dấu nháy, sau sudo / env / xargs…),
    // để không chặn nhầm `cat docs/ssh-setup.md` hay `grep rsync README.md`.
    [
        /(^|[;&|(`"']|\$\(|\b(sudo|xargs|exec|time|nohup|env)\s+(\S+=\S+\s+)*)\s*(\S*\/)?(curl|wget|nc|ncat|scp|rsync|ssh|ftp|sftp|telnet)(?=\s|$)/,
        'Gọi mạng / gửi dữ liệu ra ngoài (prompt injection, lộ secret)',
    ],
    // rm có cả cờ đệ quy (-r / -R / --recursive) và cờ ép (-f / --force), viết liền hay tách, thứ tự bất kỳ.
    [/\brm\b(?=[^;&|]*\s(-\w*[rR]\w*|--recursive)(\s|$))(?=[^;&|]*\s(-\w*f\w*|--force)(\s|$))/, 'Xoá đệ quy (rm -rf)'],
    [/\bgit\s+push\b/, 'git push: người push, agent không push'],
    [
        /\bgit\s+(reset\s+--hard|clean\s+-\w*f|checkout\s+(--\s+)?\.(\s|$)|restore\s+(--\S+\s+)*\.(\s|$)|stash\s+(drop|clear)\b|branch\s+-D\b)/,
        'Huỷ thay đổi / ghi đè lịch sử git',
    ],
    [/\bgit\s+commit\b.*--amend|\bgit\s+rebase\b/, 'Sửa lịch sử git (amend / rebase)'],
    [
        /\b(flask\s+db|alembic)\s+downgrade\b|\bprisma\s+migrate\s+reset\b|\brails\s+db:(drop|reset|rollback)\b|\bartisan\s+migrate:(fresh|reset|rollback)\b|\bknex\s+migrate:rollback\b|\bsequelize\s+db:migrate:undo\b|\bmanage\.py\s+flush\b/,
        'Rollback / reset migration: chỉ người chạy trên DB local',
    ],
    [/\b(DROP\s+(TABLE|DATABASE|SCHEMA)|TRUNCATE\s+(TABLE\s+)?\w)/i, 'Xoá bảng / dữ liệu DB'],
    [/\bdocker(-compose|\s+compose)?\s+.*\bdown\b.*(-v|--volumes)\b|\bdocker\s+(volume|system)\s+prune\b/, 'Xoá volume / dữ liệu docker'],
    [/(^|[\s'"=/<])\.env(\.(?!example\b|sample\b|template\b)[\w.-]+)?(?=$|[\s'";|&)>])/, 'Đọc / ghi file .env (secret); .env.example thì được'],
    [/\bdeploy[\w.-]*\.env\b(?!\.example)|\bdeploy\.sh\b/, 'File deploy / env của server'],
    [/\b(printenv|env)\s*($|\|)/, 'In toàn bộ biến môi trường'],
    [/\b(npm|yarn|pnpm)\s+publish\b|\btwine\s+upload\b/, 'Phát hành gói ra ngoài'],
    // Riêng của duti-entertainment (AGENTS.md mục 3, 7, 12): đăng bài và deploy do người chạy.
    [/(^|[;&|(]\s*)(bash\s+)?(\.\/)?scripts\/publish\.sh(?!\s+accounts\b)(?![^;&|]*--dry-run)/, 'Đăng bài: chỉ người chạy (xem trước: --dry-run)'],
    [/(^|[;&|(]\s*)(bash\s+)?(\.\/)?scripts\/((app|ui|game)_deploy|ecr_push)\.sh\b/, 'Deploy / đẩy image: người chạy'],
    [/(^|[;&|(]\s*)(npx\s+)?(vercel|eas\s+(build|submit|update))\b/, 'Deploy / phát hành app: người chạy'],
];
// ---------------------------------------------------------

let cmd = '';
try {
    cmd = JSON.parse(readFileSync(0, 'utf8'))?.tool_input?.command ?? '';
} catch {
    process.exit(0);
}

for (const [re, reason] of RULES) {
    if (re.test(cmd)) {
        try {
            appendFileSync(LOG, `${new Date().toISOString()}\tBLOCKED\t${reason}\t${cmd.replace(/\s+/g, ' ')}\n`);
        } catch {}
        process.stderr.write(`[block-commands] Lệnh bị chặn: ${reason}. Nếu thật sự cần, đưa lệnh cho người chạy.\n`);
        process.exit(2);
    }
}
process.exit(0);
