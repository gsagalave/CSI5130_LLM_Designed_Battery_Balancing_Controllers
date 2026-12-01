"""Project-summary values used by the offline result replay."""

CASES = ("Held-out 1", "Held-out 2")
CANDIDATE_CROSSING_SECONDS = (0.040054, 0.039713)
WARNING_COUNTS = {
    "candidate": (1, 0),
    "NNLS": (0, 0),
}
RESULTS = {
    "Final spread (reported value)": {
        "candidate": (0.00608, 0.00427),
        "NNLS": (0.01152, 0.00856),
    },
    "Mean SOC drop (reported value)": {
        "candidate": (1.23651, 0.87316),
        "NNLS": (0.54009, 0.62380),
    },
}
