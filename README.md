# Yangilik Telegram bot

O‘zbekiston va jahon yangiliklarini ochiq RSS lentalardan olib, har 2 soatda Telegramga **sarlavha + orijinal havola** formatida yuboradi. Sun’iy intellekt API kaliti talab qilinmaydi.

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

- `--once`: bir marta news olib, Telegramga yuboradi.
- `--interval 7200`: har 2 soatda takrorlaydi.

Yangilik manbalari `news_bot.py` fayldagi `FEEDS` ro‘yxatida o‘zgartiriladi.
