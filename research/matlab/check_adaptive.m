function failed = check_adaptive()
%CHECK_ADAPTIVE  LMS, NLMS and RLS: y = w'*u, e = d - y.
[c, t] = load_case('adaptive');
u = t.signals.u_I + 1i * t.signals.u_Q;
d = t.signals.d_I + 1i * t.signals.d_Q;
M = c.taps;
failed = 0;
names = {'lms', 'nlms', 'rls'};
for a = 1:3
    w = zeros(M, 1);
    P = eye(M) / (c.rls_delta * c.input_power);
    e = zeros(size(d));
    past = zeros(M, 1);
    for n = 1:numel(u)
        past = [u(n); past(1:end-1)];              % newest sample first
        e(n) = d(n) - w' * past;
        switch names{a}
            case 'lms'
                w = w + c.lms_mu * past * conj(e(n));
            case 'nlms'
                w = w + c.nlms_mu / (1e-6 * c.input_power * M + past' * past) * past * conj(e(n));
            case 'rls'
                k = P * past / (c.rls_forgetting + real(past' * P * past));
                w = w + k * conj(e(n));
                P = (P - k * (past' * P)) / c.rls_forgetting;
                P = (P + P') / 2;
        end
    end
    reference = t.errors.([names{a} '_I']) + 1i * t.errors.([names{a} '_Q']);
    weights = t.weights.([names{a} '_I']) + 1i * t.weights.([names{a} '_Q']);
    failed = failed + compare([upper(names{a}) ' error signal'], e, reference, 1e-8);
    failed = failed + compare([upper(names{a}) ' weights'], w, weights, 1e-8);
end
end
