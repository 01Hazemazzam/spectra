function failed = compare(name, mine, reference, tolerance)
%COMPARE  Largest difference relative to the largest reference value. Returns 1 on failure.
mine = mine(:);
reference = reference(:);
if numel(mine) ~= numel(reference)
    fprintf('  FAILED  %-34s %d values instead of %d\n', name, numel(mine), numel(reference));
    failed = 1;
    return
end
difference = max(abs(mine - reference)) / max(max(abs(reference)), realmin);
failed = double(~(difference <= tolerance));
if failed
    verdict = 'FAILED';
else
    verdict = 'passed';
end
fprintf('  %s  %-34s difference %.1e, allowed %.0e\n', verdict, name, difference, tolerance);
end
