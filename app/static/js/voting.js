// Candidate card selection and vote submission UX

document.addEventListener("DOMContentLoaded", () => {
  const cards = document.querySelectorAll(".sv-candidate-card");
  const continueBtn = document.getElementById("continueToConfirmBtn");
  const selectedLabel = document.getElementById("selectedCandidateLabel");

  if (!cards.length) return;

  const updateSelection = () => {
    let chosenName = "";
    cards.forEach((card) => {
      const radio = card.querySelector('input[type="radio"]');
      if (radio && radio.checked) {
        card.classList.add("selected");
        chosenName = card.dataset.candidateName || "Selected Candidate";
      } else {
        card.classList.remove("selected");
      }
    });

    if (continueBtn) {
      continueBtn.disabled = !chosenName;
    }
    if (selectedLabel) {
      selectedLabel.textContent = chosenName
        ? `Selected: ${chosenName}`
        : "Select one candidate above to proceed.";
    }
  };

  cards.forEach((card) => {
    card.addEventListener("click", () => {
      const radio = card.querySelector('input[type="radio"]');
      if (radio && !radio.disabled) {
        radio.checked = true;
        updateSelection();
      }
    });
  });

  document.querySelectorAll('input[name="candidate_id"]').forEach((radio) => {
    radio.addEventListener("change", updateSelection);
  });

  updateSelection();

  // Prevent accidental double-clicks on final confirmation submit
  const finalForm = document.getElementById("finalVoteSubmitForm");
  if (finalForm) {
    finalForm.addEventListener("submit", () => {
      const btn = finalForm.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        btn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2" role="status"></span>Submitting Ballot...';
      }
    });
  }
});
