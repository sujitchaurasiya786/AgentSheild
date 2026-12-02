document.querySelectorAll(".decision").forEach((form) => {
  const note = form.querySelector("textarea");
  form.querySelector('[value="approve"]').addEventListener("click", () => note.setCustomValidity(""));
  form.addEventListener("submit", (event) => {
    if (event.submitter?.value === "reject" && !note.value.trim()) {
      event.preventDefault();
      note.setCustomValidity("Enter a note explaining the rejection.");
      note.reportValidity();
      note.focus();
    }
  });
  note.addEventListener("input", () => note.setCustomValidity(""));
});
