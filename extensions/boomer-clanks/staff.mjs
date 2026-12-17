/** Who sits where, and what they look like from across the room. */
const people = [
    { id: "linda", name: "Linda", title: "Executive Assistant", hair: "#8a4b2a", style: "bob", skin: "#f1c9a5", shirt: "#9c3d54", glasses: true },
    { id: "tom", name: "Tom", title: "Analyst", hair: "#3a2c22", style: "short", skin: "#d9a577", shirt: "#4c6f94" },
    { id: "gary", name: "Gary", title: "Senior Manager, Spreadsheets", hair: "#a9a49a", style: "bald", skin: "#f0c3a0", shirt: "#e9e6da", glasses: true, tie: "#2c6b45" },
    { id: "dale", name: "Dale", title: "The IT Department", hair: "#6e6457", style: "long", skin: "#e8b88f", shirt: "#3b3f46", beard: true },
    { id: "doug", name: "Doug", title: "Procurement", hair: "#c8a24a", style: "short", skin: "#f3cba8", shirt: "#c98a2b", tie: "#7d2b2b" },
    { id: "tyler", name: "Tyler", title: "Intern", hair: "#1f1a17", style: "curly", skin: "#8d5a3a", shirt: "#3f9a8c" },
    { id: "craig", name: "Craig", title: "Director, PMO", hair: "#5b3a22", style: "short", skin: "#eebd97", shirt: "#dfe7f2", tie: "#1f4fa3" },
    { id: "phyllis", name: "Phyllis", title: "Legal and Records Retention", hair: "#dcd9d2", style: "bun", skin: "#f3d2b5", shirt: "#5a4a7a", glasses: true },
    { id: "barb", name: "Barb", title: "HR and Refrigerator Policy", hair: "#c4502f", style: "big", skin: "#f5cfb0", shirt: "#d6628f" },
    { id: "ron", name: "Ron", title: "EVP, Operations", hair: "#d8d5cd", style: "short", skin: "#e9ad88", shirt: "#ffffff", tie: "#a32020" },
];

const HAIR = {
    short: '<path d="M11 13V8h2V6h10v2h2v5h-2v-3H13v3z"/>',
    bald: '<path d="M10 15v-4h2v4zM24 15v-4h2v4z"/>',
    bob: '<path d="M10 20V8h2V6h12v2h2v12h-3v-9H13v9z"/>',
    long: '<path d="M10 22V8h2V6h12v2h2v14h-3V10H13v12z"/>',
    curly: '<path d="M10 13V8h1V6h2V4h3v1h4V4h3v2h2v2h1v5h-2v-2h-2v-1H14v1h-2v2z"/>',
    bun: '<path d="M15 5V2h6v3h3v2h2v6h-2v-3H12v3h-2V7h2V5z"/>',
    big: '<path d="M8 20V8h2V5h3V3h10v2h3v3h2v12h-4v-9H12v9z"/>',
};

/** A person behind a monitor, drawn in 36 by 34 fat pixels. */
export function portrait({ hair, style, skin, shirt, glasses, beard, tie }) {
    return `<svg viewBox="0 0 36 34" shape-rendering="crispEdges" aria-hidden="true">
<g class="person"><path fill="${shirt}" d="M8 34v-8h3v-2h14v2h3v8z"/><path fill="${skin}" d="M12 8h12v13h-2v4h-8v-4h-2z"/>
${beard ? `<path fill="${hair}" d="M12 16h12v6h-2v2h-8v-2h-2zM16 18v1h4v-1z" fill-rule="evenodd"/>` : '<path fill="#8a3b34" d="M16 18h4v1h-4z"/>'}
<path fill="#222" d="M14 13h2v2h-2zM20 13h2v2h-2z"/>${glasses ? '<path fill="#5c5348" fill-rule="evenodd" d="M12 12h5v1h2v-1h5v4h-5v-2h-2v2h-5zM13 13v2h3v-2zM20 13v2h3v-2z"/>' : ""}
${tie ? `<path fill="${tie}" d="M17 25h2v8h-2z"/>` : ""}<g fill="${hair}">${HAIR[style]}</g></g>
<path fill="#8b877c" d="M0 32h36v2H0z"/><path fill="#d6d2c8" d="M1 21h13v9H1z"/><path class="screen" d="M3 23h9v5H3z"/><path fill="#a8a396" d="M5 30h5v2H5z"/>
</svg>`;
}

export default people;
