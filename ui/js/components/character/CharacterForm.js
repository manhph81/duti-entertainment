// New character (modal) and edit form: character.json (name, description, identity, seed, strength, lora_scale, voice)
// + prompt.txt (the prompt of the sample pictures). The description must start with "<Tên>, …".

import { html } from '../../util/html.js';
import { Field, Submit, input } from './style.js';
import { VoiceOptions } from '../VoiceSelect.js';

const DESC_HINT = 'Tiếng Anh, bắt đầu bằng “<Tên>, …” — viết nguyên văn vào mọi cảnh có nhân vật (tuổi, gương mặt, tóc, kính, trang phục).';

export function NewCharacterForm() {
  return html`
    <form data-char-form="new" class="space-y-3">
      <div class="grid gap-3 sm:grid-cols-2">
        ${Field('Mã thư mục (a-z, 0-9, -)', html`<input name="id" required pattern="[a-z0-9][a-z0-9\\-]{1,39}" placeholder="vd: mai-toc-ngan" class="w-full ${input}">`)}
        ${Field('Tên', html`<input name="name" required maxlength="40" placeholder="vd: Mai" class="w-full ${input}">`)}
      </div>
      ${Field('Mô tả', html`<textarea name="description" required minlength="10" maxlength="3000" rows="4" placeholder="Mai, a 22-year-old Vietnamese woman with short black hair, …" class="w-full ${input}"></textarea>`, DESC_HINT)}
      ${Field('Nhận dạng ngắn (tuỳ chọn)', html`<textarea name="identity" maxlength="1000" rows="2" placeholder="a 22-year-old Vietnamese woman with a soft oval face, short black bob…" class="w-full ${input}"></textarea>`,
        'Chỉ gương mặt/tóc — dùng khi tạo dataset để giữ đúng mặt. Trống = lấy phần đầu của mô tả.')}
      ${Field('Seed', html`<input name="seed" type="number" min="0" value="4" class="w-32 ${input}">`)}
      <p class="text-[11px] text-amber-600 dark:text-amber-400">Nhân vật là người do AI tạo. Ảnh tham chiếu chỉ dùng ảnh AI hoặc ảnh của người đã đồng ý.</p>
    </form>`;
}

export function EditCharacterForm(c, voices = []) {
  return html`
    <form data-char-form="edit" data-keep="edit" class="space-y-3">
      <div class="grid gap-3 sm:grid-cols-[minmax(0,1fr)_8rem_8rem_8rem]">
        ${Field('Tên', html`<input name="name" required maxlength="40" value="${c.name || ''}" class="w-full ${input}">`)}
        ${Field('Seed', html`<input name="seed" type="number" min="0" value="${c.seed ?? 4}" class="w-full ${input}">`)}
        ${Field('Bám ref ở cảnh', html`<input name="strength" type="number" min="0" max="0.9" step="0.05" value="${c.strength ?? 0}" class="w-full ${input}">`, '0 = không (khuyên dùng)')}
        ${Field('Độ mạnh LoRA', html`<input name="lora_scale" type="number" min="0.1" max="1.5" step="0.05" value="${c.lora_scale ?? 1}" class="w-full ${input}">`)}
      </div>
      ${Field('Giọng đọc của nhân vật', html`
        <select name="voice" class="block w-full sm:w-96 ${input}">${VoiceOptions(voices, c.voice || '', { blank: 'Theo config (tts.voice)' })}</select>`,
        voices.length ? 'Mọi job có nhân vật này đọc bằng giọng này (trừ job đã chọn giọng riêng). Đổi ở đây: job đã có giọng sẽ thành “cần đọc lại”.'
          : html`Chưa có danh sách giọng — mở <a href="#/voices" class="underline">Kho giọng</a> → Tải danh sách giọng.`)}
      ${Field('Mô tả (character.json → description)', html`<textarea name="description" required minlength="10" maxlength="3000" rows="5" class="w-full ${input}">${c.description || ''}</textarea>`, DESC_HINT)}
      ${Field('Nhận dạng ngắn (identity — dùng khi tạo dataset)', html`<textarea name="identity" maxlength="1000" rows="3" class="w-full ${input}">${c.identity || ''}</textarea>`)}
      ${Field('Prompt ảnh mẫu (prompt.txt)', html`<textarea name="prompt" maxlength="4000" rows="5" class="w-full ${input}">${c.prompt || ''}</textarea>`,
        'Model chỉ đọc chữ: đường dẫn ảnh trong prompt không có tác dụng — dùng “Ảnh tham chiếu” khi tạo ảnh mẫu.')}
      ${Submit('Lưu', 'save')}
    </form>`;
}
