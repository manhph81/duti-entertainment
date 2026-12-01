// Single source for navigation: the Sidebar menu, page titles/breadcrumbs and which view module a hash loads.
// `step` = the UI-PLAN step that builds the real view (until then the view shows a placeholder).

export const NAV = [
  {
    group: 'Tổng quan',
    items: [
      { id: 'dashboard', path: '/dashboard', label: 'Bảng điều khiển', icon: 'layout-dashboard', view: 'DashboardView', step: 6 },
    ],
  },
  {
    group: 'Sáng tạo',
    items: [
      { id: 'create', path: '/create', label: 'Tạo video', icon: 'wand-sparkles', badge: 'HOT', view: 'CreateView', step: 5 },
      { id: 'series', path: '/series', label: 'Series', icon: 'list-video', badge: 'MỚI', view: 'SeriesView', step: 6 },
      { id: 'characters', path: '/characters', label: 'Nhân vật', icon: 'user-round', badge: 'MỚI', view: 'CharactersView', step: 6 },
      { id: 'anim', path: '/anim', label: 'Làm hoạt hình 2D', icon: 'drama', badge: 'MỚI', view: 'AnimView', step: 6 },
      { id: 'beat', path: '/beat', label: 'Tách beat', icon: 'audio-waveform', badge: 'MỚI', view: 'BeatView', step: 6 },
      { id: 'channels', path: '/channels', label: 'Kênh', icon: 'tv', badge: 'MỚI', view: 'ChannelsView', step: 6 },
    ],
  },
  {
    group: 'Giải trí',
    items: [
      { id: 'game', path: '/game', label: 'Duti Paint (game)', icon: 'gamepad-2', badge: 'MỚI', view: 'GameView', step: 6 },
    ],
  },
  {
    group: 'Quản lý',
    items: [
      { id: 'videos', path: '/videos', label: 'Video của tôi', icon: 'clapperboard', view: 'VideosView', step: 3 },
      { id: 'queue', path: '/queue', label: 'Hàng đợi & lịch sử', icon: 'list-ordered', view: 'QueueView', step: 6 },
      { id: 'voices', path: '/voices', label: 'Kho giọng', icon: 'mic', view: 'VoicesView', step: 6 },
      { id: 'music', path: '/music', label: 'Thư viện nhạc', icon: 'music', view: 'MusicView', step: 6 },
    ],
  },
  {
    group: 'Hệ thống',
    items: [
      { id: 'system', path: '/system', label: 'Trạng thái & cấu hình', icon: 'activity', view: 'SystemView', step: 6 },
      { id: 'publish-setup', path: '/publish-setup', label: 'Hướng dẫn tạo app đăng bài', icon: 'book-open', view: 'PublishSetupView', step: 6 },
    ],
  },
];

export const DEFAULT_PATH = '/videos';

export function findRoute(path) {
  for (const g of NAV) {
    for (const item of g.items) {
      if (path === item.path || path.startsWith(`${item.path}/`)) return { ...item, group: g.group };
    }
  }
  return null;
}
