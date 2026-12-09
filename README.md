# Sahifa

Sahifa o‘zbekcha PDF hujjatlardagi matnni ma’no bo‘yicha qidiradi. Har bir natijada fayl nomi, PDF sahifasi, matn parchasi va o‘xshashlik foizi ko‘rinadi. Sahifa havolasi asl PDFni o‘sha joyda ochadi.

## Linux serverda ishga tushirish

Serverda Docker Engine hamda Docker Compose v2 kerak. Birinchi yig‘ishda Docker Hub, PyPI va Hugging Face’ga internet orqali ulanish kerak bo‘ladi. Model CPUda ishlaydi va API kaliti talab qilinmaydi.

```sh
git clone https://github.com/Jumanazarov-Shukrullo/uzbek-pdf-search.git && cd uzbek-pdf-search
docker compose up --build --wait
```

Serverning o‘zida [http://localhost:8000](http://localhost:8000) manzilini oching. Masofadagi server uchun o‘z kompyuteringizda SSH orqali portni yo‘naltiring va shu manzilni brauzerda oching.

```sh
ssh -N -L 8000:127.0.0.1:8000 foydalanuvchi@server
```

1. **PDF yuklash** tugmasi orqali bir yoki bir nechta fayl tanlang.
2. Holati **Qidiruvga tayyor** bo‘lgan fayllar qidiruvda qatnashadi. Navbat va tayyorgarlik holatlari sahifada avtomatik yangilanadi.
3. So‘z, ibora yoki savol kiriting. Natijalar yonidagi **Sahifani ochish** havolasi PDFdagi joyni ko‘rsatadi.

PDFlar va indeks PostgreSQL’ning Docker volume’ida saqlanadi. Xizmatlarni to‘xtatish uchun `docker compose stop` buyrug‘idan foydalaning. Standart sozlama HTTP portini faqat serverning loopback manziliga bog‘laydi. Ilovada login talab qilinmagani uchun jamoaviy kirishni ichki tarmoq yoki reverse proxy orqali boshqaring.

| Sozlama | Vazifasi | Standart qiymat |
| --- | --- | --- |
| `PORT` | Serverdagi HTTP port | `8000` |
| `BIND_HOST` | Docker porti bog‘lanadigan server manzili | `127.0.0.1` |
| `DJANGO_ALLOWED_HOSTS` | Qo‘shimcha IP manzillar yoki domenlar, vergul bilan ajratiladi | Bo‘sh |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Zarur bo‘lsa, reverse proxy uchun to‘liq URLlar | Bo‘sh |
| `EMBEDDING_THREADS` | Model uchun har bir jarayondagi CPU oqimlari | `2` |

## Qidiruv qanday ishlaydi

1. Django REST Framework PDF va uning holatini PostgreSQL’ga yozadi. Alohida worker navbatni olib, pypdf yordamida sahifama-sahifa matn ajratadi. Worker qayta ishga tushsa, chala qolgan hujjat qayta ishlanadi.
2. Matn bir sahifa ichida taxminan 180 tokenli parchalarga bo‘linadi. Kesish joyi imkon qadar gap oxirida tanlanadi. Qo‘shni parchalar 30 token atrofida ustma-ust tushadi. Parcha o‘z sahifa raqami bilan saqlanadi.
3. `multilingual-e5-small` so‘rov va parchalarni 384 o‘lchamli birlik vektorlarga aylantiradi. Model `query:` va `passage:` prefikslarini oladi. ONNX Runtime CPU uchun kvantlangan modelni ishlatadi. Docker yig‘ishda modelning belgilangan reviziyasi yuklanadi va SHA-256 orqali tekshiriladi. [Model tavsifi](https://huggingface.co/intfloat/multilingual-e5-small) · [ONNX eksporti](https://huggingface.co/Xenova/multilingual-e5-small)
4. So‘rov lotin va kirill yozuvlarida tayyorlanadi. PostgreSQL har parchada ustun bo‘lgan yozuvni aniqlaydi va o‘sha yozuvdagi so‘rovni ishlatadi. `pgvector` ma’no yaqinligini, `pg_trgm` esa so‘z shakllari yaqinligini hisoblaydi. Har bir PDF sahifasidan eng yuqori ball olgan parcha tanlanadi. Dastur eng yaqin 10 tagacha sahifani ball bo‘yicha kamayish tartibida qaytaradi va matnni asl yozuvida ko‘rsatadi.

Kichik hujjatlar to‘plamida barcha tayyor parchalarni to‘g‘ridan to‘g‘ri hisoblash yetarli. Bitta PostgreSQL bazasi asl PDFlarni, navbatni va vektorlarni saqlaydi. Fayl o‘chirilganda uning barcha parchalari ham o‘chiriladi. Qidiruv va indekslash uchun matn ilova ishlayotgan serverda qayta ishlanadi.

### O‘xshashlik foizi

```text
semantik_ball = clamp(1 − cosine_distance, 0, 1)
so‘z_ball     = strict_word_similarity(so‘rov, parcha)
asosiy_ball   = 0.65 × semantik_ball + 0.35 × so‘z_ball
foiz          = round(100 × asosiy_ball × yozuv_koeffitsiyenti, 1)
```

Kosinus yaqinligi ma’nosi o‘xshash matnlarni topishga yordam beradi. `strict_word_similarity` kichik harflarga o‘tkazilgan va apostroflari bir ko‘rinishga keltirilgan matnda so‘z chegaralarini saqlagan holda uch belgili bo‘laklarni solishtiradi. Yozuv koeffitsiyenti asl so‘rov uchun 1, o‘girilgan so‘rov uchun 0,98. Masalan, bir xil yozuvda semantik ball 0,82 va so‘z balli 0,50 bo‘lsa, o‘xshashlik 70,8% chiqadi. Natijalar yaxlitlashdan oldingi ball bilan saralanadi. Ballni ehtimollik sifatida talqin qilish uchun alohida kalibrlash kerak. [pgvector](https://github.com/pgvector/pgvector) · [PostgreSQL pg_trgm](https://www.postgresql.org/docs/17/pgtrgm.html)

## O‘zbekcha PDFlar bilan sinov

2026-yil 9-dekabr kuni to‘rtta ochiq LexUZ PDF fayli brauzer orqali yuklandi. Ilova 247 sahifadan 1 593 ta parcha ajratdi. Har bir so‘rov uchun javob joylashgan sahifa PDF matnidan alohida tekshirildi. Jadvaldagi o‘rin kutilgan sahifaning birinchi ko‘rinishini bildiradi. LexUZ’dagi PDFlar yangi tahrirda o‘zgarganda sahifa raqamlari siljishi mumkin.

| Yuklangan fayl | Sahifa | Manba |
| --- | ---: | --- |
| Mehnat kodeksi.pdf | 205 | [LexUZ PDF](https://lex.uz/docs/-6257288?type=pdf) |
| Iste’molchi huquqlari.pdf | 16 | [LexUZ PDF](https://lex.uz/docs/-4704?type=pdf) |
| Shaxsga doir ma’lumotlar.pdf | 13 | [LexUZ PDF](https://lex.uz/docs/-4396419?type=pdf) |
| Elektron raqamli imzo.pdf | 13 | [LexUZ PDF](https://lex.uz/docs/-6234904?type=pdf) |

| So‘rov | Kutilgan sahifa | O‘rin va ball | Skrinshot |
| --- | --- | --- | --- |
| ish haqi qanday hisoblanadi | Mehnat kodeksi, 97–98 | 1-o‘rin, 97-sahifa, 76,7% | [Natijalar](docs/screenshots/01-ish-haqi.png) |
| Xodim yiliga kamida necha kun ta’tilga chiqishi mumkin? | Mehnat kodeksi, 83 | 2-o‘rin, 64,7% | [Natijalar](docs/screenshots/02-tatil.png) |
| Sotib olgan buyumim buzilgan chiqsa, yangisiga almashtirishadimi? | Iste’molchi huquqlari, 7 | 5-o‘rin, 59,6% | [Natijalar](docs/screenshots/03-almashtirish.png) |
| Men haqimdagi ma’lumotlar kerak bo‘lmay qolganda qachon o‘chiriladi? | Shaxsga doir ma’lumotlar, 5 | 2-o‘rin, 61,9% | [Natijalar](docs/screenshots/04-malumot.png) |
| Elektron imzomning muddati tugamasidan oldin arizani qachon yuborishim kerak? | Elektron raqamli imzo, 11 | 1-o‘rin, 70,0% | [Natijalar](docs/screenshots/05-imzo.png) |
| Me’yordan ko‘p ishlasam necha baravar haq beriladi? | Mehnat kodeksi, 99 | 3-o‘rin, 61,8% | [Natijalar](docs/screenshots/06-qoshimcha-ish.png) |
| Oyligimni qanchada bir berishlari shart? | Mehnat kodeksi, 96 | Kuchli o‘ntalikdan tashqarida | [Natijalar](docs/screenshots/07-oylik-muddati.png) |
| Yangi xodim qancha vaqtgacha tekshiruv davrida ishlaydi? | Mehnat kodeksi, 47 | Kuchli o‘ntalikdan tashqarida | [Natijalar](docs/screenshots/08-sinov-muddati.png) |
| Kafolati bor tovar buzilsa, kamchiligi necha kunda tuzatilishi kerak? | Iste’molchi huquqlari, 8 | 7-o‘rin, 62,1% | [Natijalar](docs/screenshots/09-kafolat.png) |
| Internetdagi hujjatga qo‘yilgan imzo oddiy imzoga qachon teng hisoblanadi? | Elektron raqamli imzo, 2 | 1-o‘rin, 67,0% | [Natijalar](docs/screenshots/10-imzo-tengligi.png) |

Faqat kosinus balli bilan kutilgan sahifa 10 so‘rovdan 7 tasida o‘ntalikka kirdi. So‘z yaqinligi qo‘shilganda bu ko‘rsatkich 8/10 bo‘ldi. Oylik to‘lash muddatiga oid so‘rovda aralash ball kutilgan sahifani pastroqqa surdi. Qo‘shimcha ish haqi va kafolatdagi ta’mir muddati uchun kerakli sahifalar qaytdi. Kartalarda shu sahifalarning boshqa bandlari ko‘rindi. Natija havolasi orqali to‘liq sahifani ochish mumkin.

Yuklash, holat yangilanishi, asl PDFni ochish va faylni o‘chirish Chrome brauzerida tekshirildi. Docker Compose Linux ARM64 konteynerlarida ishga tushirildi. Model Linux x86-64 konteynerida ham tarmoqsiz vektor hosil qildi.

### Model tanlovi

Bir xil 1 593 parcha va 10 so‘rov uchta kvantlangan ONNX modelda solishtirildi. Har bir modelda bir xil 65/35 ball ishlatildi. Vektorlarni yaratish vaqti bir kompyuterda, 4 CPU oqimida o‘lchandi.

| Model | Birinchi 10 natijada kutilgan sahifa | Vektorlarni yaratish vaqti |
| --- | ---: | ---: |
| multilingual-e5-small | 8/10 | 15,6 soniya |
| multilingual-e5-base | 9/10 | 37,6 soniya |
| uzbek-e5-small | 8/10 | 16,9 soniya |

Standart model sifatida `multilingual-e5-small` tanlandi. Uning ONNX fayli 118 MB, indekslash vaqti qisqaroq va topshiriqdagi ish haqi savolida kutilgan sahifa birinchi o‘rinda. [multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base) · [uzbek-e5-small](https://huggingface.co/sukhrobnurali/uzbek-e5-small)

### Lotin va kirill yozuvi bo‘yicha qayta sinov

Bir lotin va bir kirill PDF birga yuklangan holda har biri uchun 12 tadan savol sinovdan o‘tkazildi. Kirill PDF haqidagi ayni savollar lotin va kirill yozuvlarida berildi. Oldindan belgilangan sahifaning birinchi o‘ntalikka kirishi va kartada mos dalil ko‘rinishi alohida tekshirildi.

| PDF va so‘rov yozuvi | Sahifa avval → hozir | Dalilli parcha avval → hozir |
| --- | ---: | ---: |
| Lotin PDF, lotin so‘rov | 11/12 → 11/12 | 10/12 → 10/12 |
| Kirill PDF, lotin so‘rov | 1/12 → 11/12 | 1/12 → 9/12 |
| Kirill PDF, kirill so‘rov | 11/12 → 11/12 | 9/12 → 9/12 |

## Cheklovlar va yaxshilash yo‘llari

- Rasm ko‘rinishidagi va matn qatlami bo‘lmagan sahifalar uchun avval OCR kerak. Aralash PDFdagi matnli sahifalar qidiriladi. Keyingi bosqichda Tesseract’ning o‘zbekcha modellari bilan OCRni workerga qo‘shish mumkin.
- Murakkab jadvallar, ustunli maket va PDF ichidagi buzilgan shrift kodlashlari ajratilgan matn tartibini buzishi mumkin. Satr va ustunlarni saqlaydigan ajratish usuli bunday hujjatlarda yordam beradi.
- So‘zlashuv tilidagi ayrim qisqa savollar yoki hujjatdagi atamadan uzoq iboralar pastroq o‘rin oladi. O‘zbekcha savol va javob parchalaridan turli mavzular bo‘yicha baholash to‘plami tuzish, so‘ng kuchliroq model yoki qayta saralashni solishtirish mumkin.
- Lotin va kirill o‘rtasidagi o‘girish harf qoidalari asosida bajariladi. Ayrim atoqli otlar, o‘zlashma so‘zlar va OCR xatolari qidiruv balliga ta’sir qilishi mumkin.
- Fayl uchun 30 MB, 400 sahifa va 4 000 parcha chegarasi bor. Kattaroq to‘plamlarda vektor indeksi va so‘z o‘xshashligiga mos indeks bilan dastlabki nomzodlarni ajratib, shu nomzodlarni qayta saralash mumkin.

## API va avtomatik sinovlar

| So‘rov | Vazifasi |
| --- | --- |
| `GET /api/documents/` | Fayllar va indeks holatlari |
| `POST /api/documents/` | `multipart/form-data` orqali bitta `file` yuklash, javob `202` |
| `DELETE /api/documents/<id>/` | PDF va indeksni o‘chirish |
| `GET /api/search/?q=…` | Sahifa bo‘yicha saralangan natijalar |
| `GET /documents/<id>/pdf/` | Asl PDF fayli |

Brauzer bosh sahifadan CSRF tokenini oladi va yuklash hamda o‘chirish so‘rovlarida yuboradi. API mijozlari shu tokenni `csrftoken` cookie va `X-CSRFToken` sarlavhasi orqali yuboradi.

```sh
docker compose exec web python manage.py test
```

Sinovlar PDF tekshiruvi, tayyorgarlik holatlari, worker uzilishidan keyingi tiklanish, o‘chirish, apostrof variantlari, lotin va kirill o‘rtasidagi qidiruv va PostgreSQL’dagi natijalar tartibini qamrab oladi.
