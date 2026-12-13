// SecureVote shared UI interactions & modal helpers

document.addEventListener("DOMContentLoaded", () => {
  // Mobile sidebar toggle
  const sidebar = document.getElementById("svSidebar");
  const toggleBtn = document.getElementById("svSidebarToggle");
  if (sidebar && toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
    });
    document.addEventListener("click", (event) => {
      if (
        sidebar.classList.contains("open") &&
        !sidebar.contains(event.target) &&
        !toggleBtn.contains(event.target)
      ) {
        sidebar.classList.remove("open");
      }
    });
  }

  // Edit Candidate Modal population
  const editCandidateModal = document.getElementById("editCandidateModal");
  if (editCandidateModal) {
    editCandidateModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      const form = document.getElementById("editCandidateForm");
      form.action = btn.dataset.action;
      document.getElementById("editCandCode").value = btn.dataset.code || "";
      document.getElementById("editCandName").value = btn.dataset.name || "";
      document.getElementById("editCandParty").value = btn.dataset.party || "";
      document.getElementById("editCandElection").value = btn.dataset.election || "";
      document.getElementById("editCandDesc").value = btn.dataset.desc || "";
    });
  }

  // Edit Voter Modal population
  const editVoterModal = document.getElementById("editVoterModal");
  if (editVoterModal) {
    editVoterModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      const form = document.getElementById("editVoterForm");
      form.action = btn.dataset.action;
      document.getElementById("editVoterName").value = btn.dataset.name || "";
      document.getElementById("editVoterCode").value = btn.dataset.code || "";
      document.getElementById("editVoterEmail").value = btn.dataset.email || "";
      document.getElementById("editVoterPhone").value = btn.dataset.phone || "";
      document.getElementById("editVoterEligible").checked = btn.dataset.eligible === "1";
    });
  }

  // Edit Election Modal population
  const editElectionModal = document.getElementById("editElectionModal");
  if (editElectionModal) {
    editElectionModal.addEventListener("show.bs.modal", (event) => {
      const btn = event.relatedTarget;
      if (!btn) return;
      const form = document.getElementById("editElectionForm");
      form.action = btn.dataset.action;
      document.getElementById("editElTitle").value = btn.dataset.title || "";
      document.getElementById("editElDesc").value = btn.dataset.desc || "";
      document.getElementById("editElInst").value = btn.dataset.inst || "";
      document.getElementById("editElStart").value = btn.dataset.start || "";
      document.getElementById("editElEnd").value = btn.dataset.end || "";
      document.getElementById("editElActive").checked = btn.dataset.active === "1";
    });
  }
});
