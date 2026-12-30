#!/usr/bin/env node
// PreToolUse hook (matcher: Edit|Write|MultiEdit) — chặn sửa test ĐÃ CÓ và fixture golden.
// Tạo bởi skill /harness. Tạo file test MỚI vẫn được. Test hỏng thì sửa code, không sửa test.
// Mở khoá có chủ đích: chạy phiên mới với ALLOW_TEST_EDITS=1 và ghi lý do vào review.md.
// Khớp: ghi log .claude/hooks/block-test-edits.log (đổi bằng BLOCK_TEST_EDITS_LOG khi chạy thử) + thoát mã 2.
import { appendFileSync, existsSync, readFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const HOOK_DIR = dirname(fileURLToPath(import.meta.url));
const PROJECT_DIR = process.env.CLAUDE_PROJECT_DIR || resolve(HOOK_DIR, '..', '..');
const LOG = process.env.BLOCK_TEST_EDITS_LOG || join(HOOK_DIR, 'block-test-edits.log');

// ---- MẪU FILE TEST / GOLDEN: đường dẫn tương đối từ gốc repo, sửa theo dự án ----
const TEST_PATTERNS = [
    /^tests\//,
    /^apps\/app\/.*\/__tests__\//,
    /^apps\/app\/e2e\//,
];
// ---------------------------------------------------------------------------------

if (process.env.ALLOW_TEST_EDITS === '1') process.exit(0);

let filePath = '';
try {
    filePath = JSON.parse(readFileSync(0, 'utf8'))?.tool_input?.file_path ?? '';
} catch {
    process.exit(0);
}
if (!filePath) process.exit(0);

const abs = resolve(PROJECT_DIR, filePath);
const rel = relative(PROJECT_DIR, abs).split(sep).join('/');
if (rel.startsWith('..')) process.exit(0); // ngoài repo: không phải việc của hook này
if (!existsSync(abs)) process.exit(0); // file test mới: cho tạo

if (TEST_PATTERNS.some((re) => re.test(rel))) {
    try {
        appendFileSync(LOG, `${new Date().toISOString()}\tBLOCKED\t${rel}\n`);
    } catch {}
    process.stderr.write(
        `[block-test-edits] Không sửa test đã có: ${rel}. Test hỏng thì sửa code. ` +
            'Thật sự phải đổi test (AC đổi): dừng, nêu lý do cho người; người mở phiên mới với ALLOW_TEST_EDITS=1.\n',
    );
    process.exit(2);
}
process.exit(0);
