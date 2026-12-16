// buyKOREA 목록 DOM(#dv-CtgryGoodsList > li)에서 보이는 값만 읽어 이 앱의 /buykorea#d=... 로 넘기는 북마클릿 본문.
// 서버가 APP 자리에 앱 주소를 넣어 javascript: 링크로 만듭니다 (/api/bookmarklet).
(function(APP){
  var L=document.querySelectorAll('#dv-CtgryGoodsList > li');
  if(!/buykorea\.org$/.test(location.hostname)||!L.length){alert('buyKOREA 판매자센터 인콰이어리 목록 화면에서 눌러 주세요.');return}
  var out=[].map.call(L,function(li){
    var a=li.querySelector('a.title'),h=a?a.getAttribute('href')||'':'',t=function(s){var e=li.querySelector(s);return e?e.textContent.trim():''};
    var p=t('.post-term .text').match(/([\d.]+)\s*~\s*([\d.]+)/)||[],im=li.querySelector('.nation img');
    return {sn:+((h.match(/inqrySn=(\d+)/)||[])[1]||0),ctgry:(h.match(/ctgryCd=(\d+)/)||[])[1]||'',title:a?a.textContent.trim():'',
      country:im?im.alt:t('.nation .text'),start:p[1]||'',end:p[2]||'',msgs:+t('.unit-message .text')||0,favs:+t('.unit-favorites .text')||0,views:+t('.unit-view .text')||0};
  }).filter(function(o){return o.sn&&o.title});
  var b=btoa(unescape(encodeURIComponent(JSON.stringify(out)))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  window.open(APP+'/buykorea#d='+b,'_blank');
})
