# 小小探險家

[瀏覽親子活動網站](https://kids-dayout-tw.vercel.app/) · [GitHub Pages](https://kkobeliu.github.io/kids-explorer/) · [更新與發布紀錄](https://github.com/kkobeliu/kids-explorer/actions/workflows/publish.yml)

這是一個適合手機、平板與電腦使用的繁體中文親子活動指南，涵蓋台北、桃園、新竹縣市、苗栗和台中。選取地區後可再選擇鄉鎮市區，活動卡會顯示場館及可查證的詳細地址。可依地區、日期、費用、室內外場地及活動類型篩選，或在月曆找出行日。愛心收藏只存在使用者當前瀏覽器。

## 資料與更新

- GitHub Actions 在台灣時間週三、四、五早上 08:00 排程啟動。GitHub 依 UTC 解讀 `0 0 * * 3,4,5`，實際啟動可能因排隊而延遲。另可在 Actions 的「更新親子活動與發布網站」選 Run workflow。
- 程式每次查詢[文化部藝文活動開放資料](https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category=4)的親子、展覽、講座等分類，篩選目標地區的親子活動，並讀取 [OPENTIX](https://www.opentix.life/) 公開節目頁、[臺北市立動物園](https://www.zoo.gov.taipei/News.aspx?n=FF99E6A67512AD9B&sms=9D72E82EC16F3E64) 教育活動表。以上資料經過篩選、摘要與格式轉換，詳情頁列出原始連結。文化部開放資料依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)使用。
- [百貨賣場](https://kids-dayout-tw.vercel.app/?venue=mall)也會定期讀取[新光三越親子活動](https://www.skm.com.tw/eventandexhibition/)、[遠東巨城特別企劃](https://www.febigcity.com/bigcity/Event/特別企劃)、[台茂報名活動](https://www.taimall.com.tw/news.php?cid=4)、[尚順育樂世界](https://www.ss-plaza.com.tw/)與 [IKEA 台灣](https://www.ikea.com.tw/zh/store/nei-hu/index) 的指定門市（內湖、小巨蛋、桃園、新竹、台中）。另依場館名稱歸類售票平台的百貨活動及常設景點。只收錄能確認日期、地點且有明確兒童或親子內容的活動，未公告或有條件的優惠不直接視為免費。社群公告及圖片內的文字無法自動辨識，少數人工核實場次會比對原始海報網址與檔期。
- 網站只發布通過驗證的資料。部分來源中斷時，程式會嘗試保留上次成功取得且尚未過期的該來源資料。主要來源全面失敗時會中止發布，保留既有網站。最新完整資料位於 gh-pages 分支的 data/events.json，main 分支的 JSON 為備份。
- 巨城、台茂和新光三越有時無法從 GitHub Actions 連線。在另一個可正常讀取公開網頁的環境執行 `python3 scripts/refresh_retail.py` 和 `python3 scripts/validate.py`，將通過檢查的 site/data/events.json 更新到 main 即會觸發發布。程式按來源比較最後成功查詢時間，當天兩邊都失敗時才會標示該商場未更新。
- 另有人工整理的常設景點，附基本開放日、票價與來源。常設資料請定期核對 `site/data/places.json`。篩選展期不代表當日必有活動或有票。場地推估、票價不明及假日異動請看內頁與官方公告。
- 此專案由 GitHub Actions 驗證與更新 gh-pages 分支，GitHub Pages 使用 Deploy from a branch 的 gh-pages 根目錄。依 [GitHub 規範](https://docs.github.com/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/disabling-and-enabling-a-workflow)，公開儲存庫若連續 60 天沒有活動，排程可能自動停用，可在 Actions 重新啟用。

## 分享網址

Vercel Hobby 使用 deploy/vercel/ 中的設定，將網頁、公開素材與資料請求轉至 GitHub Pages。更新內容只需要原有的 GitHub Actions 排程，網址列會保留 Vercel 網域。若日後增加新的根目錄檔案，請更新對應的 rewrites 並在 deploy/vercel/ 重新發布。不同網域的瀏覽器收藏各自獨立。

## 本機檢查

使用 Python 3.12 和 Node.js 24，不需要額外套件。於專案根目錄執行以下命令。

```sh
python3 -m unittest discover -s scripts
node --test tests/events.test.mjs
python3 scripts/refresh.py
python3 scripts/validate.py
python3 -m http.server 3000 --directory site
```

瀏覽 http://localhost:3000/ 可查看網站。若只要使用現有範例快照，可跳過 refresh.py。

## 素材

首頁插畫由 AI 生成。活動圖片優先使用對應節目的 OPENTIX 海報、商場與文化部官方活動圖片或逐筆核對的場館與動物園照片。來源和圖說保存在 site/data/photos.json 及活動資料中，圖片由來源網站提供。無圖時顯示活動類型與場館。標題使用[源泉圓體](https://github.com/ButTaiwan/gensen-font) 2.100 的繁體中文子集，依 [SIL OFL 1.1](site/assets/OFL.txt) 授權。
