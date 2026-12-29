// Where the focus is after a click. Good forms move it to the field that needs attention.
() => {
  const element = focusedElement();
  if (!element) return { focus: "", focus_label: "" };
  return { focus: describeControl(element).key.slice(0, 200), focus_label: callIt(element) };
};
