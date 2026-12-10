# MADAR LUXE GLASS — Candidate 13

Start according to the original README. Use `/?ui=luxe` and select graphite for Obsidian. In a company workspace, choose «مركز الإجراءات» / «إجراء جديد» in the header, search, or reorder your personal shortcuts. In Customer 360 and the shared entity files, use «ترتيب الإجراءات». The normal URL retains original UI. See `docs/unified/CANDIDATE-12.md` for scope and limitations. Do not replace newer repository releases without reviewing delta.

Tests: `node --check web/app.js`; `LUXE_SCREENSHOTS=/tmp/luxe12 python tests/browser_luxe_candidate12.py`; `LUXE_SCREENSHOTS=/tmp/luxe12-regression python tests/browser_luxe_candidate07.py`; `python -m unittest discover -s tests -p 'test_master*.py'`; `python -m unittest discover -s tests -p 'test_restricted_views.py'`.

Candidate 13: master account → company → «دورة البيع» or «الأتمتة». See `docs/unified/CANDIDATE-13.md`. Run `python tests/browser_luxe_candidate13.py`.

Candidate 21: see `docs/unified/CANDIDATE-21.md`. Open `/?ui=luxe` on a running local server. The separate V21 HTML replay is read-only and can be opened in a browser without the server.

Candidate 34: see `docs/unified/CANDIDATE-34.md`. Open `/?ui=luxe` → الزيارات والمتابعات → اكتساب العملاء. SQLite migration 057.

Candidate 35: see `docs/unified/CANDIDATE-35.md`. Open `/?ui=luxe` → المبيعات → مركز المبيعات. SQLite schema unchanged (57).

Candidate 36: see `docs/unified/CANDIDATE-36.md`. Open `/?ui=luxe` → العمليات → الموردون والاستلام → مركز المشتريات. SQLite schema unchanged (57).

Candidate 37: see `docs/unified/CANDIDATE-37.md`. Open `/?ui=luxe` → المخزون or عهدتي → مركز المخزون والعهد. SQLite schema unchanged (57).

Candidate 38: see `docs/unified/CANDIDATE-38.md`. Open `/?ui=luxe` → المالية → الحسابات والأواجل → مركز الإدارة المالية. SQLite schema unchanged (57).

Candidate 39: see `docs/unified/CANDIDATE-39.md`. Open `/?ui=luxe` → الزيارات والمتابعات → الأداء والمستهدفات (or search مركز إدارة الفريق). SQLite schema unchanged (57).

Candidate 40: see `docs/unified/CANDIDATE-40.md`. Open `/?ui=luxe` → الزيارات والمتابعات → مركز العمل الميداني. SQLite schema unchanged (57).

Candidate 41: see `docs/unified/CANDIDATE-41.md`. Open `/?ui=luxe` → search «مركز الإغلاق اليومي» (or «مراجعة نهاية اليوم» from rep's Today). SQLite schema unchanged (57).

Candidate 42: see `docs/unified/CANDIDATE-42.md`. Open `/?ui=luxe` → التقارير. SQLite schema unchanged (57).

Candidate 43: see `docs/unified/CANDIDATE-43.md`. Open `/?ui=luxe` → الإدارة → إدارة الشركة (owner); master → إدارة الشركة for central configuration. SQLite schema unchanged (57).

Candidate 44: see `docs/unified/CANDIDATE-44.md` for integrated acceptance, retests and production blockers.
