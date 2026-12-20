import '@testing-library/jest-dom/vitest';

// jsdom throws where a browser does nothing when the editor asks to collapse an empty selection
for (const method of ['collapseToStart', 'collapseToEnd'] as const) {
  const original = Selection.prototype[method];

  Selection.prototype[method] = function (this: Selection) {
    if (this.rangeCount) original.call(this);
  };
}
