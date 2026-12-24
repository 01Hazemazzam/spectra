function failed = run_all()
%RUN_ALL  Repeat selected SPECTRA calculations in MATLAB and compare the numbers.
%   Needs base MATLAB R2019a or newer, no toolbox. SPECTRA itself never needs MATLAB.
%   Every check computes its result from the formulas in documentation/theory/CONVENTIONS.md,
%   not from the SPECTRA code.
checks = {@check_spectrum, @check_filters, @check_modulation, ...
          @check_detection, @check_adaptive, @check_equalizer};
failed = 0;
for k = 1:numel(checks)
    fprintf('\n%s\n', func2str(checks{k}));
    failed = failed + checks{k}();
end
if failed == 0
    fprintf('\nAll checks passed.\n');
else
    fprintf('\n%d checks FAILED.\n', failed);
end
end
