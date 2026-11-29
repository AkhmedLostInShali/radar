# Ручной экспорт для jRCT и CDE/ChiCTR

Оба реестра не отдают машиночитаемых данных без обхода защиты:

- **jRCT** (Япония): публичного JSON API нет, форма поиска защищена CSRF-токеном,
  результаты рендерятся на стороне клиента. Коннектор фиксирует статус `unavailable`
  и не подменяет данные.
- **CDE / ChiCTR** (Китай): антибот-защита, ответ `202` / JS-челлендж. Коннектор
  фиксирует `unavailable`.

Чтобы включить эти источники в срез, положите сюда CSV с колонками:

```
registry_id,title,molecule_name,other_names,phase,status,sponsor,conditions,countries,start_date,event_date,url
```

Правила заполнения:

- `registry_id` — идентификатор записи (`jRCT2031240001`, `CTR20241234`);
- `other_names` — коды разработки и синонимы через `;` (участвуют в дедупликации);
- `phase` — `1`, `2`, `1/2`, `2/3`, `3`;
- `conditions` и `countries` — через `;`;
- `start_date`, `event_date` — ISO `YYYY-MM-DD`. `event_date` — дата последнего
  обновления записи в реестре;
- `url` — постоянная ссылка на запись.

Файлы:

- `jp_export.csv` — jRCT;
- `cn_export.csv` — CDE/ChiCTR.

Пример строки:

```csv
jRCT2031240001,Study of ABC-123 in advanced solid tumors,ABC-123,AB-123;ABC123,2,RECRUITING,Example Pharma K.K.,Solid Tumor;NSCLC,Japan,2025-09-01,2026-03-14,https://jrct.mhlw.go.jp/en-latest-detail/jRCT2031240001
```

Записи из ручного экспорта попадают в срез с провенансом `manual_export`, поэтому в
интерфейсе и отчёте видно, какие данные пришли вручную.
