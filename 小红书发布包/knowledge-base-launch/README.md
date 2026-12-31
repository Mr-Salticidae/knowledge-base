# 小红书首发图文发布包

这是「跳蛛先生 · AIGC 创作知识库」的小红书首发图文包。

## 文件

- `cards.html`: 8 张卡片的可预览 HTML。
- `cards_export/`: 已导出的 1080x1440 PNG 图片。
- `小红书发布文案.md`: 标题、正文、标签和置顶评论。
- `export_cards.mjs`: 用 Playwright 重新导出 PNG 的脚本。

## 重新导出

需要 Node.js 18+。

```powershell
npm install
npm run export
```

如果是首次安装 Playwright，可能还需要：

```powershell
npx playwright install chromium
```
