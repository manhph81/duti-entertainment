// Menu of the app = NAV of the old ui/js/routes.js (same groups, labels, paths; ADR-0010 §1 keeps the route names).
// `phase` = the PLAN Track UI step that builds the real screen (until then the route shows ScreenPlaceholder).
import {
  Activity, AudioWaveform, BookAudio, BookOpen, Clapperboard, Drama, Gamepad2, LayoutDashboard, ListOrdered, ListVideo, Mic,
  Music, Tv, UserRound, WandSparkles, type LucideIcon,
} from 'lucide-react-native';

export interface NavItem {
  id: string;
  path: string;
  label: string;
  icon: LucideIcon;
  badge?: string;
  phase: 'U1' | 'U2' | 'U3';
}

export interface NavGroup {
  group: string;
  items: NavItem[];
}

export const NAV: NavGroup[] = [
  { group: 'Tổng quan', items: [
    { id: 'dashboard', path: '/dashboard', label: 'Bảng điều khiển', icon: LayoutDashboard, phase: 'U1' },
  ] },
  { group: 'Sáng tạo', items: [
    { id: 'create', path: '/create', label: 'Tạo video', icon: WandSparkles, badge: 'HOT', phase: 'U1' },
    { id: 'series', path: '/series', label: 'Series', icon: ListVideo, badge: 'MỚI', phase: 'U2' },
    { id: 'characters', path: '/characters', label: 'Nhân vật', icon: UserRound, badge: 'MỚI', phase: 'U2' },
    { id: 'anim', path: '/anim', label: 'Làm hoạt hình 2D', icon: Drama, badge: 'MỚI', phase: 'U3' },
    { id: 'beat', path: '/beat', label: 'Tách beat', icon: AudioWaveform, badge: 'MỚI', phase: 'U3' },
    { id: 'dub', path: '/dub', label: 'Lồng tiếng truyện', icon: BookAudio, badge: 'MỚI', phase: 'U3' },   // ADR-0059, not in ui/ (app only)
    { id: 'channels', path: '/channels', label: 'Kênh', icon: Tv, badge: 'MỚI', phase: 'U2' },
  ] },
  { group: 'Giải trí', items: [
    { id: 'game', path: '/game', label: 'Duti Paint (game)', icon: Gamepad2, badge: 'MỚI', phase: 'U3' },
  ] },
  { group: 'Quản lý', items: [
    { id: 'videos', path: '/videos', label: 'Video của tôi', icon: Clapperboard, phase: 'U1' },
    { id: 'queue', path: '/queue', label: 'Hàng đợi & lịch sử', icon: ListOrdered, phase: 'U1' },
    { id: 'voices', path: '/voices', label: 'Kho giọng', icon: Mic, phase: 'U2' },
    { id: 'music', path: '/music', label: 'Thư viện nhạc', icon: Music, phase: 'U2' },
  ] },
  { group: 'Hệ thống', items: [
    { id: 'system', path: '/system', label: 'Trạng thái & cấu hình', icon: Activity, phase: 'U2' },
    { id: 'publish-setup', path: '/publish-setup', label: 'Hướng dẫn tạo app đăng bài', icon: BookOpen, phase: 'U3' },
  ] },
];

export const DEFAULT_PATH = '/videos';

export function findNav(path: string): (NavItem & { group: string }) | null {
  for (const g of NAV) {
    for (const item of g.items) {
      if (path === item.path || path.startsWith(`${item.path}/`)) return { ...item, group: g.group };
    }
  }
  return null;
}

/** Old hash links (`/ui/#/videos/0003`, kept in LINE messages / bookmarks) → the app path, or null. */
export function pathFromLegacyHash(hash: string | undefined): string | null {
  const m = /^#(\/(?!\/)[\w\-/.]*)(\?.*)?$/.exec(hash ?? '');      // never "//host" (another site)
  return m && m[1] ? `${m[1]}${m[2] ?? ''}` : null;
}

/** Width (px) from which the menu sits beside the content (Tailwind `md`); below it the menu is a drawer. */
export const WIDE_MIN = 768;

/** What the menu button does at this window width: fold the side menu (wide) or open the drawer (phone). */
export function menuButtonAction(width: number): 'collapse' | 'drawer' {
  return width >= WIDE_MIN ? 'collapse' : 'drawer';
}
