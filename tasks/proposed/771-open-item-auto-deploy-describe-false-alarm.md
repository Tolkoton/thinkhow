# 771 — Auto-deploy: збій мережі на describe не має позначати вже розгорнуту версію як невдалу

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: auto-deploy-describe-false-alarm

## Що сталося
2026-12-03 08:02–08:15Z cron-прохід scripts/auto_deploy.py чотири рази впав на першому кроці (gcloud run services describe, NameResolutionError до oauth2.googleapis.com), хоча d067a9c уже працювала з 05:58Z (revision thinkhow-00034-zfw). release() записав 'failed d067a9c' у journal.log і відкрив питання 770 «версію не розгорнуто» — хибне: розгортання не пробувалось. Кожен наступний прохід у збої дописував ще один рядок failed.

- Записано: 2026-12-03T10:50:50Z, агент
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
У scripts/auto_deploy.py помилку кроку describe (до будь-якої дії зі збіркою чи сервісом) не записувати як failed commit і не відкривати питання на task board: рядок 'later <sha>: describe failed' у cron.log, наступний прохід спробує знову; питання — лише якщо describe падає довше ніж N проходів поспіль. Тест у tests/test_auto_deploy.py: describe exit 1 → journal без failed, notify не викликано.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
