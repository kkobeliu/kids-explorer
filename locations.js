// Explicit district names keep road names and venue text out of the area label.
// New data from the activity feeds and the year-round venue guides use the same lookup.
const districts = {
  台北市: '中正區 大同區 中山區 松山區 大安區 萬華區 信義區 士林區 北投區 內湖區 南港區 文山區',
  桃園市: '桃園區 中壢區 平鎮區 八德區 楊梅區 蘆竹區 大溪區 龍潭區 龜山區 大園區 觀音區 新屋區 復興區',
  新竹縣: '竹北市 竹東鎮 新埔鎮 關西鎮 湖口鄉 新豐鄉 芎林鄉 橫山鄉 北埔鄉 寶山鄉 峨眉鄉 尖石鄉 五峰鄉',
  新竹市: '東區 北區 香山區',
  苗栗縣: '苗栗市 頭份市 竹南鎮 後龍鎮 通霄鎮 苑裡鎮 卓蘭鎮 造橋鄉 西湖鄉 頭屋鄉 公館鄉 銅鑼鄉 三義鄉 大湖鄉 獅潭鄉 三灣鄉 南庄鄉 泰安鄉',
  台中市: '中區 東區 南區 西區 北區 北屯區 西屯區 南屯區 太平區 大里區 霧峰區 烏日區 豐原區 后里區 石岡區 東勢區 新社區 潭子區 大雅區 神岡區 大肚區 沙鹿區 龍井區 梧棲區 清水區 大甲區 外埔區 大安區 和平區',
};
const regions = Object.entries(districts).map(([county, names]) => [county, names.split(' ')]);

export function withLocation(event) {
  if (event.address === '苗栗縣卓蘭鎮' && event.venue.startsWith('老庄社區活動中心')) {
    // The activity feed only lists the town. The county register lists the building.
    event = {...event, address:'苗栗縣卓蘭鎮信義路15號',
      references:[...(event.references ?? []), 'https://data.gov.tw/dataset/173930']};
  }
  if (event.address === '新竹市東區' && event.title.includes('朗朗故事樹')) {
    event = {...event, venue:'朗朗小書房（主辦）', setting:'待確認', inferredSetting:false,
      contact:'https://www.facebook.com/sunnybookshouse/'};
  }
  const value = event.address.normalize('NFKC').replaceAll('臺','台').trim()
    .replace(/^(?:台灣\s*)?(?:\d{3,6}\s*)?(?:台灣\s*)?/, '');
  const counties = regions.filter(([county]) => county.startsWith(event.city));
  for (const [county, names] of counties) {
    // Requiring the whole name distinguishes 新竹市東區 from 新竹縣竹北市.
    const hasCounty = value.startsWith(county);
    const tail = (hasCounty ? value.slice(county.length) : value).trimStart();
    const district = names.find(name => tail.startsWith(name));
    if (!district) continue;
    const locality = county + district;
    const street = tail.slice(district.length).trim();
    return {...event, locality, address:locality + street, street};
  }
  const region = counties.find(([county]) => value.startsWith(county))?.[0] ?? event.city;
  return {...event, address:value, locality:region, street:value === region ? '' : value};
}
