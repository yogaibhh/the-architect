// Everything a visitor can do with one click, without leaving the page. Links are left out.
// Equal controls, such as one "Add" button per product, are tried once.
({ clickable, fields }) => {
  const VALUES = {
    text: "Test", search: "Test", textarea: "Test", password: "Test-1234", tel: "0812345678",
    email: "name@example.com", url: "https://example.com", number: "1", date: "2026-01-15",
    time: "10:00", month: "2026-01", week: "2026-W03", "datetime-local": "2026-01-15T10:00",
  };
  const everyField = [...document.querySelectorAll(fields)];
  const fill = (form) => everyField.flatMap((field, index) => {
    const value = VALUES[field.type];
    const isOpen = field.form === form && value && !field.disabled && !field.readOnly;
    return isOpen && field.checkVisibility() ? [{ index, value }] : [];
  });
  const steps = new Map();
  [...document.querySelectorAll(clickable)].forEach((element, index) => {
    const box = element.getBoundingClientRect();
    if (!element.checkVisibility({ visibilityProperty: true }) || !box.width || !box.height) return;
    if (element.disabled || element.ariaDisabled === "true") return;
    const { key } = describeControl(element), label = callIt(element);
    if (!steps.has(key)) steps.set(key, { key, label, index, values: [] });
    const values = element.form && element.type === "submit" ? fill(element.form) : [];
    const filled = `${key} with values`;
    if (values.length && !steps.has(filled)) steps.set(filled, { key: filled, label, index, values });
  });
  return [...steps.values()];
};
