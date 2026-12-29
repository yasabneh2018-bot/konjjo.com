const tg=window.Telegram?.WebApp; tg?.ready(); tg?.expand();
const initData=tg?.initData||"";
const isAdminLoginPath=location.pathname==="/ladmin"||location.pathname==="/ladmin/";
const $=s=>document.querySelector(s);
let people=[],activeMatch=null,me=null,matchedTargetId=null,matchedTargetName="",matchesById={},nearbyMode=false,telegramLoginBotUsername="",adminOverview=null,activeAdminTool="";
const profileActions=new Map();
const headers={"Content-Type":"application/json","X-Telegram-Init-Data":initData};
const welcomeNotificationDetail="We're glad you're here. Explore profiles, like people you connect with, and start chatting when you match. Keep conversations respectful, and use Report & Block if you need help.";
function toast(s){const t=$("#toast");t.textContent=s;t.style.display="block";setTimeout(()=>t.style.display="none",2600)}
async function api(path,opts={}){const isForm=opts.body instanceof FormData;const authHeaders=isForm?{"X-Telegram-Init-Data":initData}:headers;const r=await fetch("/api"+path,{...opts,headers:{...authHeaders,...opts.headers}});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||"Request failed");return d}
function mountTelegramLoginWidget(botUsername,containerId="telegramLoginWidget",callback="onTelegramAuth"){const container=$("#"+containerId);if(!container)return;if(initData||location.protocol!=="https:"){container.classList.add("hidden");return}const username=(botUsername||"").replace(/^@/,"");if(!username){container.classList.add("hidden");return}telegramLoginBotUsername=username;if(container.parentElement?.closest(".hidden"))return;if(container.dataset.botUsername===username){container.classList.remove("hidden");return}container.replaceChildren();container.dataset.botUsername=username;const script=document.createElement("script");script.async=true;script.src="https://telegram.org/js/telegram-widget.js?22";script.dataset.telegramLogin=username;script.dataset.size="large";script.dataset.userpic="false";script.dataset.onauth=`${callback}(user)`;container.appendChild(script);container.classList.remove("hidden")}
async function loadPaymentConfig(showError=false){try{const c=await api("/config",{cache:"no-store"});$("#price").textContent=c.price+" ETB";$("#telebirr").textContent=c.telebirr;$("#cbe").textContent=c.cbe;$("#telebirrHolder").textContent=c.telebirr_holder||"Set by administrator";$("#cbeHolder").textContent=c.cbe_holder||"Set by administrator";const username=(c.bot_username||"konjjoobot").replace(/^@/,"");const appLink=`https://t.me/${username}?startapp`;["telegramTextLogin","signupTelegramLogin"].forEach(id=>{const link=$("#"+id);if(link)link.href=appLink});mountTelegramLoginWidget(username);mountTelegramLoginWidget(username,"adminTelegramLoginWidget","onAdminTelegramAuth")}catch(error){if(!initData){mountTelegramLoginWidget("konjjoobot");mountTelegramLoginWidget("konjjoobot","adminTelegramLoginWidget","onAdminTelegramAuth")}if(showError)toast("Unable to load payment details: "+error.message);else console.error("Unable to load payment details.",error)}}
setInterval(()=>{if(!$("#premiumView").classList.contains("hidden"))loadPaymentConfig()},5000);
window.addEventListener("focus",()=>{if(!$("#premiumView").classList.contains("hidden"))loadPaymentConfig()});
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!$("#premiumView").classList.contains("hidden"))loadPaymentConfig()});
function show(id){["startSplash","adminLogin","auth","discover","register","chat","matchOverlay"].forEach(x=>$("#"+x).classList.add("hidden"));$("#"+id).classList.remove("hidden");if(id==="auth"&&telegramLoginBotUsername)mountTelegramLoginWidget(telegramLoginBotUsername);if(id==="adminLogin")mountTelegramLoginWidget(telegramLoginBotUsername||"konjjoobot","adminTelegramLoginWidget","onAdminTelegramAuth");document.body.classList.toggle("start-splash",id==="startSplash");document.body.classList.toggle("app-home",id==="discover");document.body.classList.toggle("admin-login",id==="adminLogin")}
function tab(name){const contentTab=name==="conversations"?"matches":name;["matches","premium","notifications","me","settings","admin"].forEach(x=>$("#"+x+"View").classList.toggle("hidden",x!==contentTab));$(".home-phone")?.classList.toggle("hidden",contentTab!=="discover");$("#discoverView")?.classList.toggle("hidden",contentTab!=="discover");$("#matchesView h2").textContent=name==="conversations"?"Your chats":"Your matches";document.querySelectorAll(".tabs button").forEach(b=>b.classList.toggle("active",b.dataset.tab===name));}
async function boot(){try{me=await api("/me");nearbyMode=Boolean(me.is_sharing_nearby);updateNearbyControl();show("discover");$("#adminTab").classList.toggle("hidden",!me.is_admin);$("#adminNotificationsButton").classList.toggle("hidden",!me.is_admin);renderProfile();if(me.is_admin){tab("admin");await loadAdmin();return}tab("discover");if(nearbyMode)await loadNearbyPeople();else await loadPeople();showWelcomeNotification();refreshUnreadNotifications();setInterval(refreshUnreadNotifications,8000)}catch(e){const message=String(e.message||"");if(message.includes("Complete your profile")||message.includes("404")){showSignupStep(1);show("register")}else if(message.includes("401")||message.includes("Missing login session")||message.includes("login session")){show("auth")}else{toast(message)}}}
function renderProfile(){
if(!me)return;
const isAdmin=Boolean(me.is_admin);
const photo=isAdmin?"/yosef-adissu.png":me.photo_url;
const name=isAdmin?"Yosef Adissu":(me.name||"My Profile");
$("#myprofile").innerHTML=photo?`<img class="profile-photo" src="${esc(photo)}" alt="${esc(name)}">`:`<div class="profile-photo profile-photo-placeholder">${esc(name?.[0]?.toUpperCase()||"?")}</div>`;
$("#profileName").textContent=name;
$("#profileMeta").textContent=isAdmin?"Co-founder & CEO · Admin":`Age: ${me.age||"-"} · ${me.gender||"Member"} · ${me.city||"Location"}`;
$("#profileBio").textContent=isAdmin?"Co-founder and Chief Executive Officer of KONJJOO.":(me.bio||"Add a short bio in Edit Profile.");
const interests=Array.isArray(me.interests)?me.interests:[];
$("#profileInterests").innerHTML=interests.map(v=>`<span>${esc(v)}</span>`).join("");
}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function showWelcomeNotification(){
const key=`welcome_seen_${me?.id||"guest"}`;
if(!me||localStorage.getItem(key))return;
const items=$("#notificationsList");
if(items&&items.textContent.includes("Welcome"))return;
localStorage.setItem(key,"1");
items?.insertAdjacentHTML("afterbegin",`<div class="notification-row welcome-notification"><img class="notification-admin-photo" src="/yosef-adissu.png" alt="Yosef Adissu"><div><span class="notification-sender">Yosef Adissu · Admin</span><b>Welcome to KONJJOO, ${esc(me.name||"there")}!</b><span class="muted">${welcomeNotificationDetail}</span></div></div>`);
}
async function loadPeople(){people=await api("/discover");renderPeople()}
async function loadNearbyPeople(){people=await api("/discover/nearby");renderPeople()}
async function loadLatestPayment(){try{const result=await api("/payments/latest",{cache:"no-store"});const payment=result.payment;$("#paymentStatus").textContent=payment?`Latest request #${payment.id}: ${String(payment.status).toUpperCase()} (${payment.method}, ${payment.amount} ETB).`:"No payment request submitted yet.";if(payment&&payment.status==="approved")$("#premiumStatus").textContent="Premium membership is active.";else if(payment&&payment.status==="rejected")$("#premiumStatus").textContent="Your previous payment was rejected. Submit a new transaction reference.";}catch(error){$("#paymentStatus").textContent="Unable to load payment status.";console.error(error)}}
document.querySelectorAll(".copy-payment").forEach(button=>button.addEventListener("click",async()=>{const target=$("#"+button.dataset.copyTarget);const text=target?.textContent?.trim();if(!text||text==="Set by administrator"){toast("Payment account is not configured yet.");return}try{await navigator.clipboard.writeText(text);button.textContent="Copied";toast("Payment account copied.");setTimeout(()=>button.textContent="Copy",1400)}catch(error){toast("Could not copy the account.")}}));
function updateNearbyControl(){const button=$("#searchNearby"),status=$("#nearbySearchStatus");if(!button||!status)return;button.textContent=nearbyMode?"Stop sharing nearby":"Search nearby";button.setAttribute("aria-pressed",String(nearbyMode));status.textContent=nearbyMode?"Your approximate location is shared with nearby users until you stop sharing.":"Search within 25 km. Your approximate location is shared while nearby search is on."}
function requestCurrentLocation(){return new Promise((resolve,reject)=>{if(!navigator.geolocation){reject(new Error("Location services are unavailable in this browser."));return}navigator.geolocation.getCurrentPosition(position=>resolve({latitude:position.coords.latitude,longitude:position.coords.longitude}),error=>{const messages={1:"Location access was denied. Allow location access to search nearby.",2:"Your current location could not be determined.",3:"Location request timed out. Try again."};reject(new Error(messages[error.code]||"Could not get your location."))},{enableHighAccuracy:false,timeout:12000,maximumAge:300000})})}
async function toggleNearbySearch(){const button=$("#searchNearby");button.disabled=true;try{if(nearbyMode){await api("/discover/nearby",{method:"DELETE"});nearbyMode=false;updateNearbyControl();await loadPeople();toast("Nearby location sharing stopped.");return}const coordinates=await requestCurrentLocation();people=await api("/discover/nearby",{method:"POST",body:JSON.stringify(coordinates)});nearbyMode=true;updateNearbyControl();renderPeople();toast(people.length?`${people.length} nearby profile(s) found.`:"No nearby profiles found yet. Other people must opt in to appear.")}catch(error){toast(error.message)}finally{button.disabled=false}}
function renderPeople(){const feed=$("#peopleFeed");if(!people.length){const message=nearbyMode?"No nearby profiles within 25 km. Other people appear when they opt in to sharing.":"No profiles match your preferences right now. Check again later.";feed.innerHTML=`<div class="centered-empty-state"><img class="empty-state-image" src="/empty-box.png" alt=""><p class="muted">${message}</p></div>`;return}feed.innerHTML=people.map(person=>{const action=profileActions.get(person.id);const status=action==="like"?"Liked":action==="pass"?"Passed":"";const photo=person.photo_url?`<img src="${esc(person.photo_url)}" alt="${esc(person.name)}">`:`<span>${esc(person.name?.[0]?.toUpperCase()||"?")}</span>`;return `<article class="profile-feed-card" data-profile-card="${person.id}"><button class="profile-feed-open" type="button" data-profile-open="${person.id}" aria-label="View ${esc(person.name)}'s profile"><div class="profile-feed-photo">${photo}</div><div class="profile-feed-copy"><h3>${esc(person.name)}, ${person.age}</h3><p class="profile-feed-meta">${esc(person.gender||"Member")}${person.city?` · ${esc(person.city)}`:""}</p><p class="profile-feed-bio">${esc(person.bio||"Tap to see the full profile.")}</p></div></button><div class="profile-feed-actions"><span class="profile-feed-action-status" aria-live="polite">${status}</span><button class="secondary" type="button" data-profile-action="pass" data-profile-id="${person.id}" ${action?"disabled":""}>Pass</button><button class="primary" type="button" data-profile-action="like" data-profile-id="${person.id}" ${action?"disabled":""}>Like</button></div></article>`}).join("")}
function updateProfileActionState(profileId,action){const card=$("#peopleFeed").querySelector(`[data-profile-card="${profileId}"]`);if(!card)return;card.querySelector(".profile-feed-action-status").textContent=action==="pending"?"Saving...":action==="like"?"Liked":action==="pass"?"Passed":"";card.querySelectorAll("[data-profile-action]").forEach(button=>{button.disabled=Boolean(action);if(action&&action!=="pending")button.textContent=button.dataset.profileAction===action?(action==="like"?"Liked":"Passed"):button.dataset.profileAction==="like"?"Like":"Pass";else button.textContent=button.dataset.profileAction==="like"?"Like":"Pass"})}
async function handleProfileAction(profileId,action){const person=people.find(candidate=>candidate.id===profileId);if(!person||profileActions.has(profileId))return;updateProfileActionState(profileId,"pending");try{let result;if(action==="like")result=await api("/like",{method:"POST",body:JSON.stringify({target_id:profileId})});else await api("/pass",{method:"POST",body:JSON.stringify({target_id:profileId})});profileActions.set(profileId,action);updateProfileActionState(profileId,action);if(action==="like"){if(result?.matched)showMatchOverlay(person);else toast("Like sent.")}else toast("Passed. Scroll back any time to review this profile.")}catch(error){updateProfileActionState(profileId,null);toast(error.message)}}
function showDiscoveryProfile(person){const name=person.name||"Profile";$("#discoveryProfilePhoto").innerHTML=person.photo_url?`<img src="${esc(person.photo_url)}" alt="${esc(name)}">`:`<span>${esc(name.trim()[0]?.toUpperCase()||"?")}</span>`;$("#discoveryProfileName").textContent=name;$("#discoveryProfileMeta").textContent=[person.age?`${person.age} years old`:"",person.gender,person.city,person.occupation].filter(Boolean).join(" · ")||"KONJJOO member";$("#discoveryProfileBio").textContent=person.bio||"No bio yet.";const interests=Array.isArray(person.interests)?person.interests:[];$("#discoveryProfileInterests").innerHTML=interests.length?interests.map(value=>`<span>${esc(value)}</span>`).join(""):"<span>No interests added yet</span>";$("#discoveryProfileOverlay").classList.remove("hidden")}
$("#peopleFeed").addEventListener("click",event=>{const target=event.target instanceof Element?event.target:null;if(!target)return;const actionButton=target.closest("[data-profile-action]");if(actionButton){handleProfileAction(Number(actionButton.dataset.profileId),actionButton.dataset.profileAction);return}const profileButton=target.closest("[data-profile-open]");if(profileButton){const person=people.find(candidate=>candidate.id===Number(profileButton.dataset.profileOpen));if(person)showDiscoveryProfile(person)}});
$("#closeDiscoveryProfile").onclick=()=>$("#discoveryProfileOverlay").classList.add("hidden");
function showMatchOverlay(person){
matchedTargetId=person.id;matchedTargetName=person.name||"them";
$("#matchName").textContent=matchedTargetName;
const setPortrait=(imgId,initialId,url,name)=>{
const img=$("#"+imgId),initial=$("#"+initialId);img.src=url||"";img.style.display=url?"block":"none";initial.textContent=name?.trim()?.[0]?.toUpperCase()||"?";initial.style.display=url?"none":"grid";
};
setPortrait("matchMyPhoto","matchMyInitial",me?.photo_url,me?.name||"Me");
setPortrait("matchTheirPhoto","matchTheirInitial",person.photo_url,person.name||"User");
$("#matchOverlay").classList.remove("hidden");
}
$("#matchStartChat").onclick=()=>{if(!matchedTargetId)return;$("#matchOverlay").classList.add("hidden");openChat(matchedTargetId,matchedTargetName)};
function scrollToNextProfile(profileId){const cards=[...$("#peopleFeed").querySelectorAll("[data-profile-card]")];const current=cards.findIndex(card=>Number(card.dataset.profileCard)===profileId);if(current>=0&&cards[current+1])cards[current+1].scrollIntoView({behavior:"smooth",block:"start"})}
$("#matchKeepExploring").onclick=()=>{$("#matchOverlay").classList.add("hidden");scrollToNextProfile(matchedTargetId)};
$("#reload").onclick=()=>boot();
$("#searchNearby").onclick=toggleNearbySearch;
let signupStep=1,editingProfile=false;
function showSignupStep(step){signupStep=step;document.querySelectorAll(".signup-step").forEach(el=>el.classList.toggle("active",Number(el.dataset.step)==step));document.querySelectorAll(".signup-progress span").forEach(el=>{const n=Number(el.dataset.step);el.classList.toggle("active",n===step);el.classList.toggle("complete",n<step);el.textContent=n<step?"✓":""});$("#signupStepCount").textContent=`Step ${step} of 5`;}
function calculateAge(birthValue){const birth=new Date(birthValue+"T00:00:00");if(Number.isNaN(birth.getTime()))return 0;const today=new Date();let age=today.getFullYear()-birth.getFullYear();const month=today.getMonth()-birth.getMonth();if(month<0||(month===0&&today.getDate()<birth.getDate()))age--;return age;}
const birthDateInput=$("#profileForm [name=birth_date]");
if(birthDateInput){const latestBirthDate=new Date();latestBirthDate.setFullYear(latestBirthDate.getFullYear()-18);birthDateInput.max=[latestBirthDate.getFullYear(),String(latestBirthDate.getMonth()+1).padStart(2,"0"),String(latestBirthDate.getDate()).padStart(2,"0")].join("-");}
document.querySelectorAll(".signup-next").forEach(button=>button.onclick=()=>{const step=document.querySelector(`.signup-step[data-step="${signupStep}"]`);const fields=[...step.querySelectorAll("input[required],select[required],textarea[required]")];if(fields.some(field=>!field.checkValidity())){fields.find(field=>!field.checkValidity())?.reportValidity();return;}if(signupStep===2){const birthDate=$("#profileForm [name=birth_date]").value;const age=birthDate?calculateAge(birthDate):(editingProfile?Number(me?.age||0):0);if(age<18){toast("You must be 18 or older.");return;}$("#profileForm [name=age]").value=String(age);}if(signupStep===5&&!step.querySelector('input[name="interests"]:checked')){toast("Choose at least one interest.");return;}showSignupStep(Number(button.dataset.next));});
$("#signupBack").onclick=()=>showSignupStep(Math.max(1,signupStep-1));
$("#profileForm").onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),birth=f.get("birth_date"),age=birth?calculateAge(birth):(editingProfile?Number(me?.age||0):0),data={name:f.get("name"),age,gender:f.get("gender"),interested_in:f.get("interested_in"),city:f.get("city")||"",occupation:f.get("occupation")||"",bio:f.get("bio")||"",interests:f.getAll("interests")};if(age<18){showSignupStep(2);toast("You must be 18 or older.");return;}if(!data.interests.length){showSignupStep(5);toast("Choose at least one interest.");return;}if(data.interests.length>12){showSignupStep(5);toast("Choose no more than 12 interests.");return;}const submit=e.target.querySelector('button[type="submit"]');submit.disabled=true;submit.textContent=editingProfile?"Saving profile...":"Creating account...";try{await api("/profile",{method:"POST",body:JSON.stringify(data)});const photo=f.get("photo");if(photo?.size){const upload=new FormData();upload.append("photo",photo);await api("/profile/photo",{method:"POST",body:upload})}toast(editingProfile?"Profile updated.":"Profile created.");editingProfile=false;birthDateInput.required=true;show("discover");tab("discover");await boot()}catch(err){toast(err.message);if(String(err.message).includes("401")||String(err.message).includes("login session"))show("auth")}finally{submit.disabled=false;submit.textContent="Create account"}};
$("#startDiscovering").onclick=()=>{$("#featureOverview").classList.add("hidden");tab("discover")};
$("#saveSettings").onclick=()=>{localStorage.setItem("profileVisibility",$("#profileVisibility").checked?"1":"0");localStorage.setItem("messageNotifications",$("#messageNotifications").checked?"1":"0");toast("Preferences saved.")};
$("#profileVisibility").checked=localStorage.getItem("profileVisibility")!=="0";$("#messageNotifications").checked=localStorage.getItem("messageNotifications")!=="0";
$("#editProfile").onclick=()=>{editingProfile=true;["name","gender","interested_in","city","occupation","bio"].forEach(key=>$("#profileForm [name="+key+"]").value=me[key]??"");$("#profileForm [name=age]").value=String(me.age||"");birthDateInput.required=false;document.querySelectorAll('#profileForm input[type="checkbox"]:not([name="interests"])').forEach(input=>input.checked=true);document.querySelectorAll('#profileForm [name="interests"]').forEach(input=>input.checked=(me.interests||[]).includes(input.value));showSignupStep(1);show("register")};
$("#profileSettings").onclick=()=>tab("settings");
$("#profileBack").onclick=()=>tab("discover");
$("#profilePhotoButton").onclick=()=>toast("Use Edit Profile to change your photo.");
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=async()=>{tab(b.dataset.tab);if(b.dataset.tab==="notifications")await loadNotifications();if(b.dataset.tab==="matches")await loadMatches();if(b.dataset.tab==="conversations")await loadMatches("No chats yet. Match with someone to start a conversation.");if(b.dataset.tab==="premium"){$("#premiumStatus").textContent=me.premium?`Premium active${me.premium_until?` until ${new Date(me.premium_until+"Z").toLocaleDateString()}`:""}.`:"Premium is not active. Submit payment details below for admin verification.";await Promise.all([loadPaymentConfig(true),loadLatestPayment()])}if(b.dataset.tab==="admin")await loadAdmin()});
$(".home-bell").onclick=()=>{tab("notifications");loadNotifications()};
async function loadNotifications(){try{const [matchesResult,premiumLikes]=await Promise.allSettled([api("/matches"),api("/premium/likes")]);const items=[];const adminPhoto='<img class="notification-admin-photo" src="/yosef-adissu.png" alt="Yosef Adissu">';
const notificationRow=(title,detail,className="")=>`<div class="notification-row ${className}">${adminPhoto}<div>${className.includes("welcome-notification")?'<span class="notification-sender">Yosef Adissu · Admin</span>':""}<b>${title}</b><span class="muted">${detail}</span></div></div>`;
items.push(notificationRow(`Welcome to KONJJOO, ${esc(me?.name||"there")}!`,welcomeNotificationDetail,"welcome-notification"));
if(matchesResult.status=== "fulfilled"&&matchesResult.value.length){items.push(notificationRow(`${matchesResult.value.length} mutual match(es)`,"Open Matches to continue chatting."));
for(const match of matchesResult.value){const messages=await api("/messages/"+match.id).catch(()=>[]);const incoming=messages.filter(m=>m.from!==me?.id).length;localStorage.setItem(`seen_messages_${me?.id||"user"}_${match.id}`,String(incoming));}}
if(premiumLikes.status=== "fulfilled"&&premiumLikes.value.length)items.push(notificationRow(`${premiumLikes.value.length} incoming like(s)`,"Premium members can view them."));
$("#notificationsList").innerHTML=items.join("");unreadRefreshVersion++;setUnreadBadge(0)}catch(e){toast(e.message)}}
let unreadMessages=0,unreadRefreshVersion=0;
function setUnreadBadge(count){
unreadMessages=count;
["notificationBadge","chatUnreadBadge"].forEach(id=>{const badge=$("#"+id);if(!badge)return;badge.textContent=String(count);badge.classList.toggle("hidden",count<1)});
}
async function refreshUnreadNotifications(){
const refreshVersion=++unreadRefreshVersion;
try{
const matches=await api("/matches");let unread=0;
for(const match of matches){
const seenKey=`seen_messages_${me?.id||"user"}_${match.id}`;
const seen=Number(localStorage.getItem(seenKey)||0);
const messages=await api("/messages/"+match.id).catch(()=>[]);
const incoming=messages.filter(m=>m.from!==me?.id).length;
if(incoming>seen)unread+=incoming-seen;
}
if(refreshVersion===unreadRefreshVersion)setUnreadBadge(unread);
}catch(e){}
}
async function loadMatches(emptyMessage="No matches yet. Like profiles to find a mutual match."){try{const ms=await api("/matches");matchesById=Object.fromEntries(ms.map(m=>[m.id,m]));$("#matches").innerHTML=ms.length?ms.map(m=>`<div class="match"><img class="match-list-photo" src="${m.photo_url?esc(m.photo_url):""}" alt=""><span><b>${esc(m.name)}</b><br><small>${m.age} · ${esc(m.city||"")}</small></span><button class="primary" data-chat="${m.id}">Chat</button></div>`).join(""):`<div class='centered-empty-state'><img class='empty-state-image' src='/empty-box.png' alt='Empty box illustration'><p class='muted'>${emptyMessage}</p></div>`;document.querySelectorAll("[data-chat]").forEach(b=>b.onclick=()=>openChat(Number(b.dataset.chat),b.parentElement.querySelector("b").textContent))}catch(e){toast(e.message)}}
async function openChat(id,name){activeMatch=id;$("#matchProfileOverlay").classList.add("hidden");$("#chatTitle").textContent="Chat with "+name;const person=matchesById[id]||people.find(p=>p.id===id)||{};$(".chat-avatar").innerHTML=person.photo_url?`<img src="${esc(person.photo_url)}" alt="">`:esc(name?.[0]?.toUpperCase()||"U");show("chat");await refreshChat()}
async function showMatchProfile(){
if(activeMatch===null){toast("No active match.");return}
let person=matchesById[activeMatch];
if(!person){
try{const matches=await api("/matches");matchesById=Object.fromEntries(matches.map(match=>[match.id,match]));person=matchesById[activeMatch]}catch(error){toast(error.message);return}
}
if(!person){toast("Match profile unavailable.");return}
const name=person.name||"Match";
$("#chatMatchPhoto").innerHTML=person.photo_url?`<img src="${esc(person.photo_url)}" alt="${esc(name)}">`:`<span>${esc(name.trim()[0]?.toUpperCase()||"?")}</span>`;
$("#chatMatchName").textContent=name;
$("#chatMatchMeta").textContent=[person.age?`${person.age} years old`:"",person.city,person.occupation].filter(Boolean).join(" · ")||"KONJJOO member";
$("#chatMatchBio").textContent=person.bio||"No bio yet.";
const interests=Array.isArray(person.interests)?person.interests:[];
$("#chatMatchInterests").innerHTML=interests.length?interests.map(value=>`<span>${esc(value)}</span>`).join(""):"<span>No interests added yet</span>";
$("#matchProfileOverlay").classList.remove("hidden");
}
async function refreshChat(){try{const el=$("#chatMessages"),wasAtBottom=el.scrollHeight-el.scrollTop-el.clientHeight<60;const ms=await api("/messages/"+activeMatch);el.innerHTML=ms.map(m=>`<div class="bubble ${m.from===me.id?"mine":""}">${esc(m.body)}</div>`).join("");if(wasAtBottom)el.scrollTop=el.scrollHeight;const incoming=ms.filter(m=>m.from!==me.id).length;localStorage.setItem(`seen_messages_${me?.id||"user"}_${activeMatch}`,String(incoming));unreadRefreshVersion++;refreshUnreadNotifications()}catch(e){toast(e.message)}}
setInterval(()=>{if(activeMatch&&!$("#chat").classList.contains("hidden"))refreshChat()},4000);
$("#back").onclick=()=>{show("discover");tab("matches");loadMatches()};
$("#openMatchProfile").onclick=showMatchProfile;
$("#closeMatchProfile").onclick=()=>$("#matchProfileOverlay").classList.add("hidden");
$("#chatReport").onclick=async()=>{const reason=prompt("Why are you reporting this user?");if(!reason)return;try{await api("/report",{method:"POST",body:JSON.stringify({target_id:activeMatch,reason})});toast("Report sent to moderators.")}catch(e){toast(e.message)}};
$("#chatBlock").onclick=async()=>{if(!confirm("Block this user? This will remove the match and prevent further chat."))return;try{await api("/block/"+activeMatch,{method:"POST"});toast("User blocked.");show("discover");tab("matches");await loadMatches()}catch(e){toast(e.message)}};
$("#chatForm").onsubmit=async e=>{e.preventDefault();const body=new FormData(e.target).get("body");try{await api("/messages",{method:"POST",body:JSON.stringify({target_id:activeMatch,body})});e.target.reset();await refreshChat()}catch(err){toast(err.message)}};
$("#paymentForm").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));try{const r=await api("/payments",{method:"POST",body:JSON.stringify(data)});$("#paymentMsg").textContent=`Request #${r.payment_id} submitted. Admin will verify it.`;e.target.reset();await loadLatestPayment()}catch(err){toast(err.message)}};
$("#loadLikes").onclick=async()=>{try{const likes=await api("/premium/likes");$("#likesList").innerHTML=likes.length?likes.map(p=>`<div class="match"><span><b>${esc(p.name)}, ${p.age}</b><br><small>${esc(p.city||"")}</small></span><button class="primary" data-like-back="${p.id}">Like back</button></div>`).join(""):"<p class='muted'>No new likes yet.</p>";document.querySelectorAll("[data-like-back]").forEach(b=>b.onclick=async()=>{try{const id=Number(b.dataset.likeBack);const person=(likes||[]).find(p=>p.id===id)||{id,name:"User"};const result=await api("/like",{method:"POST",body:JSON.stringify({target_id:id})});if(result.matched){person.name=result.name||person.name;showMatchOverlay(person)}else{toast("Like sent.");b.closest(".match").remove()}}catch(e){toast(e.message)}})}catch(e){toast(e.message)}}; 
async function loadAdmin(){try{adminOverview=await api("/admin/overview");const d=adminOverview;$("#adminStats").innerHTML=[["👥","Users",d.users],["💗","Matches",d.matches],["👑","Premium",d.premium_users],["⚠️","Reports",d.open_reports_count]].map(([icon,label,value])=>`<article class="admin-stat"><span aria-hidden="true">${icon}</span><b>${esc(value)}</b><small>${label}</small></article>`).join("");$("#adminIdentity").textContent=`Admin ID: ${d.admin_id}`}catch(e){toast(e.message)}}
function adminRows(items,kind){return items.map(item=>{if(kind==="payment")return `<div class="adminrow"><div><b>Payment #${item.id}</b><br><small>User ${item.telegram_id} · ${esc(item.method)} · ${item.amount} ETB · Ref ${esc(item.reference)}</small></div><span><button class="primary" data-admin="payment" data-id="${item.id}" data-status="approved">Approve</button><button class="secondary" data-admin="payment" data-id="${item.id}" data-status="rejected">Reject</button></span></div>`;if(kind==="report")return `<div class="adminrow"><div><b>Report #${item.id}</b><br><small>User ${item.reporter_id} reported ${item.reported_id}: ${esc(item.reason)}</small></div><span><button class="secondary" data-admin="ban" data-id="${item.reported_id}">Ban</button><button class="primary" data-admin="resolve" data-id="${item.id}">Resolve</button></span></div>`;const joined=item.created_at?new Date(item.created_at).toLocaleDateString():"";const verification=item.is_adult_verified?"Verified":"Needs review";const userActions=kind==="verify"?`<button class="primary" data-admin="verify" data-id="${item.telegram_id}">Verify</button>`:item.telegram_id===me?.id?"":`<button class="secondary" data-admin="${item.is_banned?"unban":"ban"}" data-id="${item.telegram_id}">${item.is_banned?"Unban":"Ban"}</button>`;return `<div class="adminrow"><div><b>${esc(item.name||"Unnamed user")}</b><br><small>ID ${item.telegram_id}${item.telegram_username?` · @${esc(item.telegram_username)}`:""}${joined?` · Joined ${esc(joined)}`:""} · ${verification}${item.is_premium?" · Premium":""}</small></div>${userActions}</div>`}).join("")}
async function openAdminTool(tool){activeAdminTool=tool;const container=$("#adminTools");container.classList.remove("hidden");const title={users:"Manage users",verify:"Profiles needing review",reports:"Open reports",payments:"Pending payments",announcement:"Send announcement"}[tool];container.innerHTML=`<header class="admin-tools-header"><h2>${title}</h2><button type="button" data-admin-close aria-label="Close">×</button></header><div class="admin-tool-content"><p class="muted">Loading…</p></div>`;const content=container.querySelector(".admin-tool-content");try{if(tool==="announcement"){content.innerHTML='<form id="adminAnnouncementForm"><label for="adminAnnouncementText">Message to Telegram-linked users</label><textarea id="adminAnnouncementText" name="message" maxlength="1000" required placeholder="Write an announcement (up to 1,000 characters)"></textarea><p class="muted">Email-only accounts and banned users will not receive this message.</p><button class="primary" type="submit">Send announcement</button></form>';$("#adminAnnouncementForm").onsubmit=async event=>{event.preventDefault();const button=event.currentTarget.querySelector('button[type="submit"]');button.disabled=true;try{const result=await api("/admin/announcements",{method:"POST",body:JSON.stringify({message:new FormData(event.currentTarget).get("message")})});toast(`Announcement delivered to ${result.sent}; ${result.failed} failed.`);event.currentTarget.reset()}catch(error){toast(error.message)}finally{button.disabled=false}};return}let items=[];if(tool==="users"||tool==="verify"){const result=await api(`/admin/users${tool==="verify"?"?unverified_only=true":""}`);items=result.users;content.innerHTML=adminRows(items,tool)||`<p class="muted">${tool==="verify"?"No profiles are waiting for review.":"No users found."}</p>`;return}items=tool==="reports"?adminOverview?.open_reports||[]:adminOverview?.pending_payments||[];content.innerHTML=adminRows(items,tool==="reports"?"report":"payment")||`<p class="muted">No ${tool==="reports"?"open reports":"payments waiting for review"}.</p>`}catch(error){content.innerHTML=`<p class="muted">${esc(error.message)}</p>`}}
async function adminAction(button){const id=button.dataset.id;try{if(button.dataset.admin==="payment"){await api(`/admin/payments/${id}/review`,{method:"POST",body:JSON.stringify({status:button.dataset.status})})}else if(button.dataset.admin==="resolve"){await api(`/admin/reports/${id}/resolve`,{method:"POST"})}else if(button.dataset.admin==="verify"){await api(`/admin/users/${id}/verify`,{method:"POST"})}else if(button.dataset.admin==="ban"||button.dataset.admin==="unban"){const banned=button.dataset.admin==="ban";if(banned&&!confirm(`Ban Telegram user ${id}?`))return;await api(`/admin/users/${id}/ban`,{method:"POST",body:JSON.stringify({banned})})}toast("Admin action completed.");await loadAdmin();if(activeAdminTool)await openAdminTool(activeAdminTool)}catch(e){toast(e.message)}}
const telegramUser=tg?.initDataUnsafe?.user;
if(telegramUser){
const fullName=[telegramUser.first_name,telegramUser.last_name].filter(Boolean).join(" ").trim();
const telegramName=fullName.length>=2?fullName:(telegramUser.username||fullName);
const nameInput=$("#profileForm [name=name]");
if(nameInput&&!nameInput.value)nameInput.value=telegramName;
$("#telegramProfileInfo").classList.remove("hidden");
$("#telegramUsernameLabel").textContent=telegramUser.username?`Telegram account: @${telegramUser.username}`:"Telegram account connected";
}
function markTelegramPhoneLinked(){
$("#telegramContactStatus").textContent="Phone linked to your account. It is not shown on your profile.";
$("#shareTelegramContact").disabled=true;
}
async function resumeAuthenticatedSession(status){if(status.has_phone)markTelegramPhoneLinked();if(status.is_admin&&initData){await api("/auth/admin/miniapp",{method:"POST",body:"{}"});await boot();return}if(status.authenticated&&status.has_profile)await boot();else if(status.authenticated){showSignupStep(1);show("register")}else boot()}
$("#shareTelegramContact").onclick=()=>{
if(typeof tg?.requestContact!=="function"){toast("Open this app in Telegram to share your phone number.");return}
const status=$("#telegramContactStatus"),button=$("#shareTelegramContact");
button.disabled=true;status.textContent="Waiting for Telegram confirmation...";
try{
tg.requestContact(shared=>{
if(shared){status.textContent="Telegram approved the phone share. Continue signup.";toast("Telegram phone sharing approved.")}
else{status.textContent="Phone not shared. You can continue signup.";button.disabled=false}
});
}catch(error){button.disabled=false;status.textContent="Telegram could not request your phone number.";toast("Could not request your phone from Telegram.")}
};
window.onTelegramAuth=async user=>{try{const result=await api("/auth/telegram",{method:"POST",body:JSON.stringify(user)});if(result.has_profile){toast("Logged in with Telegram.");await boot();return}toast("Telegram account verified. Create your profile.");showSignupStep(1);show("register");const name=[user.first_name,user.last_name].filter(Boolean).join(" ").trim()||user.username||"";if(name)$("#profileForm [name=name]").value=name}catch(e){toast(e.message)}};
window.onAdminTelegramAuth=async user=>{try{await api("/auth/admin/telegram",{method:"POST",body:JSON.stringify(user)});toast("Administrator signed in.");await boot()}catch(e){toast(e.message)}};

if($("#telegramSignup"))$("#telegramSignup").onclick=()=>{showSignupStep(1);show("register");toast("Create your profile to finish Telegram sign up.")};
if($("#telegramLogin"))$("#telegramLogin").onclick=()=>boot();
let authMode="signup";
function setAuthMode(mode){authMode=mode;const signup=mode=== "signup";$("#authTitle").textContent=signup?"Create Your Account":"Log in";$("#authSubtitle").textContent=signup?"Join us and start your journey.":"Welcome back. Please log in.";$("#authNameLabel").style.display=signup?"block":"none";$("#authSubmit").textContent=signup?"Sign up":"Log in";$("#authFooterText").textContent=signup?"Already have an account?":"Don't have an account?";$("#authModeToggle").textContent=signup?"Log in":"Sign up";$("#telegramButtonText").textContent="Open Mini App in Telegram";$("#auth .auth-divider span").textContent=signup?"Or sign up with email":"Or log in with email";$("#forgotPassword").style.display=signup?"none":"inline";$("#authTermsRow").style.display=signup?"flex":"none";$("#authTerms").required=signup}
$("#authModeToggle").onclick=()=>setAuthMode(authMode=== "signup"?"login":"signup");
$("#authFooterText").style.pointerEvents="none";
setAuthMode("signup");
$(".password-toggle").onclick=e=>{const input=$("#authForm [name=password]");const show=input.type=== "password";input.type=show?"text":"password";e.currentTarget.textContent=show?"○":"◉"};
function closeHomeMenu(){["homeMenu","homeMenuBackdrop"].forEach(id=>$("#"+id)?.classList.add("hidden"))}
$(".home-menu").onclick=()=>{["homeMenu","homeMenuBackdrop"].forEach(id=>$("#"+id)?.classList.remove("hidden"))};
$(".home-menu-close").onclick=closeHomeMenu;
$("#homeMenuBackdrop").onclick=closeHomeMenu;
document.querySelectorAll("[data-menu-tab]").forEach(b=>b.onclick=()=>{const name=b.dataset.menuTab;closeHomeMenu();tab(name);if(name==="premium"){$("#premiumStatus").textContent=me?.premium?"Premium membership is active.":"Premium is not active. Submit payment details below for admin verification.";Promise.all([loadPaymentConfig(true),loadLatestPayment()])}});
$("#adminNotificationsButton").onclick=()=>{tab("admin");loadAdmin()};
$("#adminSignIn").onclick=async()=>{if(initData){try{await api("/auth/admin/miniapp",{method:"POST",body:"{}"});await boot()}catch(error){toast(error.message)}return}show("adminLogin")};
$("#adminLoginBack").onclick=()=>isAdminLoginPath?window.location.assign("/"):show("startSplash");
$("#adminBack").onclick=()=>isAdminLoginPath?window.location.assign("/"):show("startSplash");
$("#adminView").addEventListener("click",event=>{const target=event.target instanceof Element?event.target:null;if(!target)return;const toolButton=target.closest("[data-admin-tool]");if(toolButton){openAdminTool(toolButton.dataset.adminTool);return}const actionButton=target.closest("[data-admin]");if(actionButton){adminAction(actionButton);return}if(target.closest("[data-admin-close]")){$("#adminTools").classList.add("hidden");activeAdminTool=""}});
$("#logoutButton").onclick=async()=>{closeHomeMenu();try{await api("/auth/logout",{method:"POST",body:"{}"})}catch(e){toast(e.message)}finally{show("auth");setAuthMode("login")}};
$("#settingsBack")?.addEventListener("click",()=>tab("discover"));
$("#settingsLogout")?.addEventListener("click",()=>$("#logoutButton").click());
$("#settingsAccount").onclick=()=>{tab("me")};
$("#settingsReport").onclick=()=>{tab("matches");toast("Open a match chat to report or block that person.")};
$("#settingsAbout").onclick=()=>toast("KONJJOO is a dating app for adults, inside Telegram.");
function openTelegramMiniApp(event){
event?.preventDefault();
if(initData){
api("/auth/status").then(resumeAuthenticatedSession).catch(error=>toast(error.message));
return;
}
const url=$("#telegramTextLogin")?.href||$("#signupTelegramLogin")?.href||"https://t.me/konjjoobot?startapp";
if(tg?.openTelegramLink)tg.openTelegramLink(url);else window.location.assign(url);
}
$("#telegramTextLogin").onclick=openTelegramMiniApp;
$("#signupTelegramLogin").onclick=openTelegramMiniApp;
$("#authForm").onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);const data={name:f.get("name")||"",email:f.get("email")||"",password:f.get("password")||""};if(!data.email||!data.password){toast("Enter your email and password.");return;}if(authMode=== "signup"&&!$("#authTerms").checked){toast("Accept the Terms and Privacy Policy to continue.");return;}const submitButton=$("#authSubmit");submitButton.disabled=true;submitButton.textContent=authMode=== "signup"?"Creating account...":"Signing in...";try{const endpoint=authMode=== "signup"?"/auth/email/signup":"/auth/email/login";const result=await api(endpoint,{method:"POST",body:JSON.stringify(data)});toast(authMode=== "signup"?"Account created.":"Signed in.");if(!result.has_profile){showSignupStep(1);show("register");$("#profileForm [name=name]").value=data.name||""}else{show("discover");await boot();}}catch(err){toast(err.message)}finally{submitButton.disabled=false;submitButton.textContent=authMode=== "signup"?"Sign up":"Sign in"}};

$("#getStarted").onclick=()=>{
  show("auth");
  if(initData){
    $("#miniAppAuth")?.classList.remove("hidden");
    $("#telegramLoginWidget")?.classList.add("hidden");
    api("/auth/status").then(status=>{
      if(status.has_phone)markTelegramPhoneLinked();
      if(status.authenticated&&status.has_profile)boot();
      else if(status.authenticated){showSignupStep(1);show("register")}
      else boot();
    }).catch(()=>boot());
  }
};

if(isAdminLoginPath)show("adminLogin");
loadPaymentConfig();

if(isAdminLoginPath){
api("/auth/status").then(status=>{
if(status.is_admin)return resumeAuthenticatedSession(status);
if(initData)toast("This Telegram account is not authorized for admin access.");
}).catch(error=>{if(initData)toast(error.message);else console.error("Unable to check the administrator session.",error)});
}else if(initData){
api("/auth/status").then(resumeAuthenticatedSession).catch(error=>{show("auth");toast(error.message)});
}else{
api("/auth/status").then(status=>{if(status.authenticated)boot()}).catch(error=>toast(error.message));
}
