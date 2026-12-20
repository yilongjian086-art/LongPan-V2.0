# V2.1 reliability diagnostics

Calibration/reliability summary for frozen out-of-sample H/D/A probabilities. No probability transformation or parameter fitting is performed.

- Classwise bins compare mean predicted probability with observed frequency separately for H, D and A.
- Top-label bins compare maximum confidence with accuracy of the argmax class.
- ECE is weighted absolute calibration gap; classwise and top-label ECE are reported separately.
- Bins are left-closed/right-open, except the final bin includes 1.0. Empty bins have null averages.
- Input class encoding: 0=H, 1=D, 2=A; probability order H,D,A.
- ECE depends on bin count; report it and never tune bins on final test data.
- This is a diagnostic, not a calibration method or production model promotion.
