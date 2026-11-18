import fs from "node:fs";
fs.mkdirSync("internal/api/static/vendor", { recursive: true });
fs.copyFileSync(
  "node_modules/cytoscape/dist/cytoscape.min.js",
  "internal/api/static/vendor/cytoscape.min.js",
);
fs.copyFileSync(
  "node_modules/cytoscape/LICENSE",
  "internal/api/static/vendor/CYTOSCAPE-LICENSE.txt",
);
console.log("Vendored Cytoscape locally; no runtime CDN");
