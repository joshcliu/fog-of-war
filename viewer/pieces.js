// Shared original silhouettes from the Fogitos replay viewer.
const shapes = {
 p:'<circle cx="24" cy="12" r="6"/><path d="M19 19h10l-2 9 6 7H15l6-7z"/><path d="M13 36h22v5H13z"/>',
 r:'<path d="M12 6h6v6h4V6h4v6h4V6h6v12l-5 4 1 12H16l1-12-5-4z"/><path d="M12 35h24v6H12z"/><path d="M17 24h14"/>',
 n:'<path d="M15 35l3-11-8 1-2-6L20 8l1-5 7 5c11 7 9 19 6 27z"/><path d="M12 36h25v5H12z"/><path d="M16 19l5-3m8-2c1 6-2 8-6 11"/><circle cx="24" cy="12" r="1.2" fill="currentColor"/>',
 b:'<path d="M24 4c-3 5-10 10-10 16 0 5 4 8 10 8s10-3 10-8c0-6-7-11-10-16z"/><path d="M26 11l-6 10m-2 8h12l3 6H15z"/><path d="M11 36h26v5H11z"/>',
 q:'<path d="M13 30L8 12l10 8 6-13 6 13 10-8-5 18z"/><circle cx="8" cy="9" r="3"/><circle cx="24" cy="5" r="3"/><circle cx="40" cy="9" r="3"/><path d="M15 31h18l2 5H13zM11 37h26v4H11z"/>',
 k:'<path d="M24 3v11m-5-6h10"/><path d="M16 29c0-5-7-8-7-13 0-7 10-7 15-1 5-6 15-6 15 1 0 5-7 8-7 13z"/><path d="M16 30h16l3 6H13zM11 37h26v4H11z"/>'
};
export function pieceSvg(piece) {
 const white = piece === piece.toUpperCase();
 return `<svg viewBox="0 0 48 48" aria-hidden="true" class="piece ${white ? "white" : "black"}">${shapes[piece.toLowerCase()] || ""}</svg>`;
}
