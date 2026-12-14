import type { Box } from './geometry';

export const ZOOM_MIN = 0.005;
export const ZOOM_MAX = 64;
const FIT_ROOM = 0.12;

export class Camera {
  scale = 0.5;
  ox = 0;
  oy = 0;
  width = 1;
  height = 1;

  toScreen(x: number, y: number): { x: number; y: number } { return { x: this.ox + x * this.scale, y: this.oy - y * this.scale }; }
  toFont(sx: number, sy: number): { x: number; y: number } { return { x: (sx - this.ox) / this.scale, y: (this.oy - sy) / this.scale }; }
  matrix(): string { return `matrix(${this.scale} 0 0 ${-this.scale} ${this.ox} ${this.oy})`; }

  resize(width: number, height: number): boolean {
    const w = Math.max(1, Math.round(width)), h = Math.max(1, Math.round(height));
    if (w === this.width && h === this.height) return false;
    this.ox += (w - this.width) / 2;
    this.oy += (h - this.height) / 2;
    this.width = w;
    this.height = h;
    return true;
  }

  fit(b: Box): void {
    const w = Math.max(1, b.x1 - b.x0), h = Math.max(1, b.y1 - b.y0);
    this.scale = clamp(Math.min(this.width / (w * (1 + 2 * FIT_ROOM)), this.height / (h * (1 + 2 * FIT_ROOM))));
    this.ox = this.width / 2 - ((b.x0 + b.x1) / 2) * this.scale;
    this.oy = this.height / 2 + ((b.y0 + b.y1) / 2) * this.scale;
  }

  zoomAt(factor: number, sx: number, sy: number): void {
    const before = this.toFont(sx, sy);
    this.scale = clamp(this.scale * factor);
    this.ox = sx - before.x * this.scale;
    this.oy = sy + before.y * this.scale;
  }

  zoomTo(scale: number): void { this.zoomAt(scale / this.scale, this.width / 2, this.height / 2); }

  pan(dx: number, dy: number): void { this.ox += dx; this.oy += dy; }
}

function clamp(s: number): number { return Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, s)); }
