// Chart.js visualization for SecureVote Results Dashboard

document.addEventListener("DOMContentLoaded", () => {
  const dataScript = document.getElementById("electionResultsData");
  if (!dataScript || typeof Chart === "undefined") return;

  let payload;
  try {
    payload = JSON.parse(dataScript.textContent);
  } catch (err) {
    console.error("Failed to parse election results JSON:", err);
    return;
  }

  const labels = payload.candidates.map((c) => c.full_name);
  const votes = payload.candidates.map((c) => c.vote_count);
  const palette = [
    "#1e3a8a",
    "#2563eb",
    "#3b82f6",
    "#0ea5e9",
    "#14b8a6",
    "#6366f1",
    "#475569",
  ];
  const colors = labels.map((_, idx) => palette[idx % palette.length]);

  const barCanvas = document.getElementById("votesBarChart");
  if (barCanvas) {
    new Chart(barCanvas, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Votes Received",
            data: votes,
            backgroundColor: colors,
            borderRadius: 8,
            maxBarThickness: 56,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.parsed.y} vote(s)`,
            },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: "#e2e8f0" },
          },
          x: {
            grid: { display: false },
          },
        },
      },
    });
  }

  const doughnutCanvas = document.getElementById("votesDoughnutChart");
  if (doughnutCanvas) {
    const hasVotes = votes.some((v) => v > 0);
    new Chart(doughnutCanvas, {
      type: "doughnut",
      data: {
        labels: hasVotes ? labels : ["No Votes Cast"],
        datasets: [
          {
            data: hasVotes ? votes : [1],
            backgroundColor: hasVotes ? colors : ["#cbd5e1"],
            borderWidth: 2,
            borderColor: "#ffffff",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: {
            position: "bottom",
            labels: {
              padding: 16,
              usePointStyle: true,
            },
          },
        },
      },
    });
  }
});
