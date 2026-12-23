## Summary

What does this change and why?

## Changes

-

## Testing

- [ ] `python -m pytest`
- [ ] `python exness_minimal.py --self-test`
- [ ] UI syntax check (`node --check src/smart_trader/desk/static/app.js`) if static assets changed

Describe any manual verification, including whether it used paper mode,
a demo account, or a local mock.

## Checklist

- [ ] Documentation, comments, commits, and this description are in English.
- [ ] No `.env`, credentials, private keys, signed headers, runtime databases,
      or real account data are included.
- [ ] Trading mutations remain opt-in and disabled by default.
- [ ] Risk gates, idempotency, and kill-switch behavior are preserved or
      improved.
- [ ] Tests were added or updated for behavior changes.
