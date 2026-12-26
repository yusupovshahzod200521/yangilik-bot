# Yangilik Telegram bot

O‘zbekiston va jahon yangiliklarini ochiq Google News RSS lentalardan olib, har 2 soatda Telegramga **sarlavha + havola** formatida yuboradi. Sun’iy intellekt API kaliti talab qilinmaydi.

## Talablar

- Python 3.10 yoki yuqoriroq
- Telegram bot tokeni (`@BotFather` orqali olinadi)

## Sozlash

```bash
export TELEGRAM_BOT_TOKEN="sizning-token"
export TELEGRAM_CHAT_ID="sizning-chat-or-kanal-id"
```

Tokenni kodga yoki repozitoriyaga yozmang.

## Ishga tushirish

```bash
python news_bot.py --once
python news_bot.py --interval 7200
```

- `--once`: bir marta yangilik olib, Telegramga yuboradi.
- `--interval 7200`: har 2 soatda takrorlaydi.
- Argumentsiz `python news_bot.py` ham 7200 soniya interval bilan ishlaydi.

Yangilik manbalari `news_bot.py` fayldagi `FEEDS` ro‘yxatida o‘zgartiriladi.

## Takroriy xabarlarning oldi olinishi

Yuborilgan havolalar `.news_bot_state.json` faylida saqlanadi. Boshqa fayl ishlatish uchun `NEWS_BOT_STATE_FILE` environment variable’ni bering. State fayl o‘chirilsa, eski yangiliklar qaytadan yuborilishi mumkin.

## Testlar

```bash
python -m unittest discover -s tests -v
```
