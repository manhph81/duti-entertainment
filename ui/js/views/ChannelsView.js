// Kênh — #/channels = list + "Thêm kênh"; #/channels/<id> = the channel profile form + "Xem prompt" (what each
// creative step receives). Profiles live in library/channels/<id>/channel.json (studio/channel.py).

import { html } from '../util/html.js';
import { on, setHTML } from '../util/dom.js';
import { Card, PageHeader } from '../components/common.js';
import { EmptyState, Spinner } from '../components/EmptyState.js';
import { openModal } from '../components/Modal.js';
import { voicesOf } from '../components/VoiceSelect.js';
import { AccountsCard } from '../components/publish/AccountsCard.js';
import { mountAccounts } from '../components/publish/accountsFlow.js';
import { ChannelCard, ChannelLearnings, ChannelProfileForm, ChannelWork, NewChannelForm, PromptPreview, profileFromForm } from '../components/channel/ChannelForm.js';

function ChannelList(data) {
  const list = data.channels || [];
  return html`
    <div class="p-4 lg:p-6 space-y-5">
      ${PageHeader('Kênh', 'Hồ sơ dùng chung cho mọi video của kênh: khán giả, giọng điệu, từ cấm, look ảnh, giọng đọc, hashtag. Chi tiết: docs/COMMANDS.md mục 4b.',
        html`<button data-channel-act="new" class="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white"><i data-lucide="plus" class="w-4 h-4"></i>Thêm kênh</button>`)}
      ${list.length ? html`<div class="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">${list.map((c) => ChannelCard(c, data.default))}</div>`
        : EmptyState({ icon: 'tv', title: 'Chưa có kênh', text: 'Bấm “Thêm kênh”. Kênh đầu tiên lưu xong sẽ là kênh mặc định của mọi video.' })}
      ${list.length && !list.some((c) => c.id === data.default && !c.draft && !c.error) ? html`<p class="text-xs text-amber-600">Chưa có kênh mặc định dùng được: lưu hồ sơ một kênh (bỏ nháp), rồi bấm “Đặt làm mặc định” nếu có nhiều kênh.</p>` : ''}
    </div>`;
}

function ChannelDetail(c, data, voices, preview, lists, work) {
  return html`
    <div class="p-4 lg:p-6 space-y-5">
      ${PageHeader(html`📺 ${c.name || c.id}`, `library/channels/${c.id}/channel.json${c.id === data.default ? ' · kênh mặc định' : ''}`,
        html`<a href="#/channels" class="text-sm text-gray-500 hover:underline">← Tất cả kênh</a>`)}
      ${c.error ? html`<p class="text-sm text-red-500">⚠ File hồ sơ lỗi: ${c.error} — sửa trực tiếp file rồi tải lại.</p>` : ''}
      ${c.draft ? html`<p class="text-sm rounded-lg border border-amber-500/40 bg-amber-500/5 text-amber-700 dark:text-amber-400 px-3 py-2">
        Nháp: đây là nội dung mẫu, <b>chưa áp dụng cho job nào</b>. Sửa cho đúng kênh rồi bấm “Lưu & áp dụng cho các job”.</p>` : ''}
      ${c.error ? '' : Card('Video & series của kênh', ChannelWork(c, { ...work, isDefault: c.id === data.default }), { icon: 'clapperboard' })}
      ${c.error ? '' : html`<div data-part="channel-accounts">${AccountsCard(null, { channel: c.id })}</div>`}
      ${c.error ? '' : Card('Bài học từ số liệu thật', ChannelLearnings(work.learnings), { icon: 'graduation-cap' })}
      ${Card('Hồ sơ kênh', ChannelProfileForm(c, voices, lists), { icon: 'pencil' })}
      ${Card('Mỗi bước sáng tạo nhận được', PromptPreview(preview), { icon: 'scroll-text',
        right: html`<button data-channel-act="preview" class="text-xs text-indigo-600 dark:text-indigo-400 hover:underline">Xem prompt</button>` })}
    </div>`;
}

export function mount(el, ctx) {
  const cid = ctx.params[0] || '';
  let data = null;
  let voices = [];
  let preview = null;
  let lists = { characters: [], tracks: [] };       // for the "điền sẵn" fields
  let accFlow = null;                               // this channel's own publish accounts (CHANNEL-PLAN P3)
  let work = { series: null, jobs: null, learnings: null };   // this channel's series + videos + lessons
  const current = () => (data?.channels || []).find((c) => c.id === cid);

  function render() {
    if (!data) { setHTML(el, html`<div class="p-4 lg:p-6">${Spinner()}</div>`); return; }
    if (!cid) setHTML(el, ChannelList(data));
    else if (!current()) setHTML(el, EmptyState({ icon: 'tv', title: `Không có kênh ${cid}`, text: 'Quay lại trang Kênh.' }));
    else { setHTML(el, ChannelDetail(current(), data, voices, preview, lists, work)); accFlow?.paint(); }
  }

  async function load() {
    try {
      const [d, vs] = await Promise.all([ctx.api.channels(), voices.length ? null : ctx.api.voices().catch(() => null)]);
      data = d;
      if (vs) voices = voicesOf(vs);
      render();
      if (cid) loadWork();
    } catch (e) {
      setHTML(el, EmptyState({ icon: 'wifi-off', title: 'Không tải được kênh', text: e.message }));
    }
  }

  async function loadWork() {
    const [series, jobs, characters, tracks, learn] = await Promise.all([
      ctx.api.seriesList({ channel: cid }).then((r) => r.items).catch(() => []),
      ctx.api.jobs({ channel: cid, size: 8 }).catch(() => ({ items: [], total: 0 })),
      lists.characters.length ? lists.characters : ctx.api.characters().catch(() => []),
      lists.tracks.length ? lists.tracks : ctx.api.music().catch(() => []),
      ctx.api.channelLearnings(cid).catch(() => ({ entries: [], file: `library/channels/${cid}/learnings.md`, shared: 0 }))]);
    work = { series, jobs, learnings: learn };
    lists = { characters, tracks };
    const typing = el.querySelector('[data-channel-form="edit"]')?.contains(document.activeElement);
    if (!typing) render();
  }

  function newChannel() {
    const modal = openModal({
      title: 'Thêm kênh',
      body: NewChannelForm(),
      actions: [
        { label: 'Huỷ', kind: 'ghost', onClick: (close) => close() },
        { label: 'Tạo', kind: 'primary', onClick: async (close) => {
          const form = modal.el.querySelector('form');
          if (!form.reportValidity()) return;
          try {
            const c = await ctx.api.createChannel(Object.fromEntries(new FormData(form)));
            close();
            ctx.toast(`Đã tạo kênh ${c.name}. Sửa hồ sơ cho đúng kênh của bạn rồi bấm Lưu.`, { type: 'success', ms: 6000 });
            ctx.navigate(`/channels/${c.id}`);
          } catch (e) { ctx.toast(e.message, { type: 'error', ms: 8000 }); }
        } },
      ],
    });
  }

  const offs = [
    on(el, 'click', '[data-channel-act]', async (e, b) => {
      if (b.dataset.channelAct === 'new') { newChannel(); return; }
      if (b.dataset.channelAct === 'default') {
        try { const r = await ctx.api.setDefaultChannel(cid); data = { ...data, default: r.default }; render(); ctx.toast(`⭐ Kênh mặc định: ${current()?.name || cid}`, { type: 'success' }); }
        catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
        return;
      }
      if (b.dataset.channelAct === 'preview') {
        try { preview = await ctx.api.channelPreview(cid); render(); } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
      }
    }),
    on(el, 'submit', '[data-channel-form="edit"]', async (e, form) => {
      e.preventDefault();
      try {
        const saved = await ctx.api.updateChannel(cid, profileFromForm(Object.fromEntries(new FormData(form))));
        data = { ...data, channels: data.channels.map((c) => (c.id === cid ? saved : c)) };
        preview = null;
        render();
        load();                                      // a draft saved once may now be the default channel
        ctx.toast('Đã lưu hồ sơ kênh — áp dụng từ bước tiếp theo của mọi video thuộc kênh.', { type: 'success' });
      } catch (err) { ctx.toast(err.message, { type: 'error', ms: 8000 }); }
    }),
  ];

  render();
  load();
  if (cid) accFlow = mountAccounts(el, ctx, { box: '[data-part="channel-accounts"]', channel: cid });
  const unregister = ctx.registerRefresh(load);
  return () => { offs.forEach((off) => off()); accFlow?.cleanup(); unregister(); };
}
