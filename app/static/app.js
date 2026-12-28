const tg=window.Telegram?.WebApp; tg?.ready(); tg?.expand();
const initData=tg?.initData||"";
const $=s=>document.querySelector(s);
let people=[],index=0,activeMatch=null,me=null,matchedTargetId=null,matchedTargetName="",matchesById={},nearbyMode=false;
const headers={"Content-Type":"application/json","X-Telegram-Init-Data":initData};
const welcomeNotificationDetail="We're glad you're here. Explore profiles, like people you connect with, and start chatting when you match. Keep conversations respectful, and use Report & Block if you need help.";
function toast(s){const t=$("#toast");t.textContent=s;t.style.display="block";setTimeout(()=>t.style.display="none",2600)}
async function api(path,opts={}){const isForm=opts.body instanceof FormData;const authHeaders=isForm?{"X-Telegram-Init-Data":initData}:headers;const r=await fetch("/api"+path,{...opts,headers:{...authHeaders,...opts.headers}});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||"Request failed");return d}
function show(id){["startSplash","auth","discover","register","chat","matchOverlay"].forEach(x=>$("#"+x).classList.add("hidden"));$("#"+id).classList.remove("hidden");document.body.classList.toggle("start-splash",id==="startSplash");document.body.classList.toggle("app-home",id==="discover")}
function tab(name){const contentTab=name==="conversations"?"matches":name;["matches","premium","notifications","me","settings","admin"].forEach(x=>$("#"+x+"View").classList.toggle("hidden",x!==contentTab));$(".home-phone")?.classList.toggle("hidden",contentTab!=="discover");$("#discoverView")?.classList.toggle("hidden",contentTab!=="discover");$("#matchesView h2").textContent=name==="conversations"?"Your chats":"Your matches";document.querySelectorAll(".tabs button").forEach(b=>b.classList.toggle("active",b.dataset.tab===name));}
async function boot(){try{me=await api("/me");nearbyMode=Boolean(me.is_sharing_nearby);updateNearbyControl();show("discover");tab("discover");$("#adminTab").classList.toggle("hidden",!me.is_admin);$("#adminNotificationsButton").classList.toggle("hidden",!me.is_admin);renderProfile();if(nearbyMode)await loadNearbyPeople();else await loadPeople();showWelcomeNotification();refreshUnreadNotifications();setInterval(refreshUnreadNotifications,8000)}catch(e){const message=String(e.message||"");if(message.includes("Complete your profile")||message.includes("404")){showSignupStep(1);show("register")}else if(message.includes("401")||message.includes("Missing login session")||message.includes("login session")){show("auth")}else{toast(message)}}}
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
async function loadPeople(){people=await api("/discover");index=0;renderPerson()}
async function loadNearbyPeople(){people=await api("/discover/nearby");index=0;renderPerson()}
function updateNearbyControl(){const button=$("#searchNearby"),status=$("#nearbySearchStatus");if(!button||!status)return;button.textContent=nearbyMode?"Stop sharing nearby":"Search nearby";button.setAttribute("aria-pressed",String(nearbyMode));status.textContent=nearbyMode?"Your approximate location is shared with nearby users until you stop sharing.":"Search within 25 km. Your approximate location is shared while nearby search is on."}
function requestCurrentLocation(){return new Promise((resolve,reject)=>{if(!navigator.geolocation){reject(new Error("Location services are unavailable in this browser."));return}navigator.geolocation.getCurrentPosition(position=>resolve({latitude:position.coords.latitude,longitude:position.coords.longitude}),error=>{const messages={1:"Location access was denied. Allow location access to search nearby.",2:"Your current location could not be determined.",3:"Location request timed out. Try again."};reject(new Error(messages[error.code]||"Could not get your location."))},{enableHighAccuracy:false,timeout:12000,maximumAge:300000})})}
async function toggleNearbySearch(){const button=$("#searchNearby");button.disabled=true;try{if(nearbyMode){await api("/discover/nearby",{method:"DELETE"});nearbyMode=false;updateNearbyControl();await loadPeople();toast("Nearby location sharing stopped.");return}const coordinates=await requestCurrentLocation();people=await api("/discover/nearby",{method:"POST",body:JSON.stringify(coordinates)});nearbyMode=true;updateNearbyControl();index=0;renderPerson();toast(people.length?`${people.length} nearby profile(s) found.`:"No nearby profiles found yet. Other people must opt in to appear.")}catch(error){toast(error.message)}finally{button.disabled=false}}
function renderPerson(){const p=people[index],el=$("#person"),featured=$("#featuredPerson");if(!p){el.innerHTML=nearbyMode?"<h2>No nearby profiles within 25 km</h2><p class='muted'>Nearby profiles appear when other people opt in to sharing.</p>":"<h2>No more profiles right now 💚</h2><p class='muted'>Check again later.</p>";featured.innerHTML="<div class='featured-placeholder'></div>";return}const photo=p.photo_url?`<img src="${esc(p.photo_url)}" alt="${esc(p.name)}">`:`<div class="featured-placeholder">${esc(p.name[0]?.toUpperCase()||"?")}</div>`;featured.innerHTML=photo+`<div class="featured-title">Find Love<br>in Telegram ♥</div>`;el.innerHTML=`${p.photo_url?`<img class="candidate-avatar" src="${esc(p.photo_url)}" alt="${esc(p.name)}">`:`<div class="initial candidate-avatar">${esc(p.name[0]?.toUpperCase()||"?")}</div>`}<div class="candidate-copy"><h3>${esc(p.name)}, ${p.age}</h3><p>📍 ${esc(p.city||"Location")}</p></div>`;el.dataset.personId=p.id}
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
$("#matchKeepExploring").onclick=()=>{$("#matchOverlay").classList.add("hidden");next()};
function next(){index++;renderPerson()}
$("#like").onclick=async()=>{const p=people[index];if(!p)return;try{const r=await api("/like",{method:"POST",body:JSON.stringify({target_id:p.id})});if(r.matched){showMatchOverlay(p)}else{toast("Like sent.");next()}}catch(e){toast(e.message)}};
$("#pass").onclick=async()=>{const p=people[index];if(!p)return;try{await api("/pass",{method:"POST",body:JSON.stringify({target_id:p.id})});next()}catch(e){toast(e.message)}};$("#reload").onclick=()=>boot();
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
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=async()=>{tab(b.dataset.tab);if(b.dataset.tab==="notifications")await loadNotifications();if(b.dataset.tab==="matches")await loadMatches();if(b.dataset.tab==="conversations")await loadMatches("No chats yet. Match with someone to start a conversation.");if(b.dataset.tab==="premium")$("#premiumStatus").textContent=me.premium?`Premium active${me.premium_until?` until ${new Date(me.premium_until+"Z").toLocaleDateString()}`:""}.`:"Premium is not active. Submit payment details below for admin verification.";if(b.dataset.tab==="admin")await loadAdmin()});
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
$("#paymentForm").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));try{const r=await api("/payments",{method:"POST",body:JSON.stringify(data)});$("#paymentMsg").textContent=`Request #${r.payment_id} submitted. Admin will verify it.`;e.target.reset()}catch(err){toast(err.message)}};
$("#loadLikes").onclick=async()=>{try{const likes=await api("/premium/likes");$("#likesList").innerHTML=likes.length?likes.map(p=>`<div class="match"><span><b>${esc(p.name)}, ${p.age}</b><br><small>${esc(p.city||"")}</small></span><button class="primary" data-like-back="${p.id}">Like back</button></div>`).join(""):"<p class='muted'>No new likes yet.</p>";document.querySelectorAll("[data-like-back]").forEach(b=>b.onclick=async()=>{try{const id=Number(b.dataset.likeBack);const person=(likes||[]).find(p=>p.id===id)||{id,name:"User"};const result=await api("/like",{method:"POST",body:JSON.stringify({target_id:id})});if(result.matched){person.name=result.name||person.name;showMatchOverlay(person)}else{toast("Like sent.");b.closest(".match").remove()}}catch(e){toast(e.message)}})}catch(e){toast(e.message)}}; 
async function loadAdmin(){try{const d=await api("/admin/overview");const payments=d.pending_payments.map(p=>`<div class="adminrow"><div><b>Payment #${p.id}</b><br><small>User ${p.telegram_id} · ${esc(p.method)} · ${p.amount} ETB · ref ${esc(p.reference)}</small></div><span><button class="primary" data-admin="payment" data-id="${p.id}" data-status="approved">Approve</button> <button class="secondary" data-admin="payment" data-id="${p.id}" data-status="rejected">Reject</button></span></div>`).join("")||"<p class='muted'>No pending payments.</p>";const reports=d.open_reports.map(r=>`<div class="adminrow"><div><b>Report #${r.id}</b><br><small>User ${r.reporter_id} reported ${r.reported_id}: ${esc(r.reason)}</small></div><span><button class="secondary" data-admin="ban" data-id="${r.reported_id}">Ban</button> <button class="primary" data-admin="resolve" data-id="${r.id}">Resolve</button></span></div>`).join("")||"<p class='muted'>No open reports.</p>";$("#adminSummary").innerHTML=`<div class="admin-profile-card"><img src="/yosef-adissu.png" alt="Yosef Adissu"><div><b>Yosef Adissu</b><br><small>Co-founder &amp; CEO · Admin</small></div></div><p>${d.users} users · ${d.premium_users} premium members</p><h3>Pending payments</h3>${payments}<h3>Open reports</h3>${reports}`;document.querySelectorAll("[data-admin]").forEach(b=>b.onclick=()=>adminAction(b))}catch(e){toast(e.message)}}
async function adminAction(button){const id=button.dataset.id;try{if(button.dataset.admin==="payment"){await api(`/admin/payments/${id}/review`,{method:"POST",body:JSON.stringify({status:button.dataset.status})})}else if(button.dataset.admin==="resolve"){await api(`/admin/reports/${id}/resolve`,{method:"POST"})}else if(button.dataset.admin==="ban"){if(!confirm(`Ban Telegram user ${id}?`))return;await api(`/admin/users/${id}/ban`,{method:"POST",body:JSON.stringify({banned:true})})}toast("Admin action completed.");await loadAdmin()}catch(e){toast(e.message)}}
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
window.onTelegramAuth=async user=>{try{const result=await api("/auth/telegram",{method:"POST",body:JSON.stringify(user)});toast(result.has_profile?"Logged in with Telegram.":"Telegram account verified. Create your profile.");await boot()}catch(e){toast(e.message)}};

if($("#telegramSignup"))$("#telegramSignup").onclick=()=>{showSignupStep(1);show("register");toast("Create your profile to finish Telegram sign up.")};
if($("#telegramLogin"))$("#telegramLogin").onclick=()=>boot();
let authMode="signup";
function setAuthMode(mode){authMode=mode;const signup=mode=== "signup";$("#authTitle").textContent=signup?"Create Your Account":"Log in";$("#authSubtitle").textContent=signup?"Join us and start your journey.":"Welcome back. Please log in.";$("#authNameLabel").style.display=signup?"block":"none";$("#authSubmit").textContent=signup?"Sign up":"Log in";$("#authFooterText").textContent=signup?"Already have an account?":"Don't have an account?";$("#authModeToggle").textContent=signup?"Log in":"Sign up";$("#telegramButtonText").textContent=signup?"Sign up with Telegram":"Log in with Telegram";$(".auth-divider span").textContent=signup?"Or sign up with email":"Or log in with email";$("#forgotPassword").style.display=signup?"none":"inline";$("#authTermsRow").style.display=signup?"flex":"none";$("#authTerms").required=signup}
$("#authModeToggle").onclick=()=>setAuthMode(authMode=== "signup"?"login":"signup");
$("#authFooterText").style.pointerEvents="none";
setAuthMode("signup");
$(".password-toggle").onclick=e=>{const input=$("#authForm [name=password]");const show=input.type=== "password";input.type=show?"text":"password";e.currentTarget.textContent=show?"○":"◉"};
function closeHomeMenu(){["homeMenu","homeMenuBackdrop"].forEach(id=>$("#"+id)?.classList.add("hidden"))}
$(".home-menu").onclick=()=>{["homeMenu","homeMenuBackdrop"].forEach(id=>$("#"+id)?.classList.remove("hidden"))};
$(".home-menu-close").onclick=closeHomeMenu;
$("#homeMenuBackdrop").onclick=closeHomeMenu;
document.querySelectorAll("[data-menu-tab]").forEach(b=>b.onclick=()=>{const name=b.dataset.menuTab;closeHomeMenu();tab(name);if(name==="premium")$("#premiumStatus").textContent=me?.premium?"Premium membership is active.":"Premium is not active. Submit payment details below for admin verification.";});
$("#adminNotificationsButton").onclick=()=>{tab("admin");loadAdmin()};
$("#premiumGo").onclick=()=>$("#premiumDetails").classList.toggle("hidden");
$("#logoutButton").onclick=async()=>{closeHomeMenu();try{await api("/auth/logout",{method:"POST",body:"{}"})}catch(e){toast(e.message)}finally{show("auth");setAuthMode("login")}};
$("#settingsBack")?.addEventListener("click",()=>tab("discover"));
$("#settingsLogout")?.addEventListener("click",()=>$("#logoutButton").click());
$("#settingsAccount").onclick=()=>{tab("me")};
$("#settingsReport").onclick=()=>{tab("matches");toast("Open a match chat to report or block that person.")};
$("#settingsAbout").onclick=()=>toast("KONJJOO is a dating app for adults, inside Telegram.");
function openTelegramMiniApp(event){
event?.preventDefault();
if(initData){
api("/auth/status").then(status=>{if(status.has_phone)markTelegramPhoneLinked();if(status.authenticated&&status.has_profile)boot();else if(status.authenticated){showSignupStep(1);show("register")}else boot()}).catch(()=>boot());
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

api("/config").then(c=>{$("#price").textContent=c.price+" ETB";$("#telebirr").textContent=c.telebirr;$("#cbe").textContent=c.cbe;const username=(c.bot_username||"konjjoobot").replace(/^@/,"");const appLink=`https://t.me/${username}?startapp`;["telegramTextLogin","signupTelegramLogin"].forEach(id=>{const link=$("#"+id);if(link)link.href=appLink})}).catch(()=>{});

if(initData){
api("/auth/status").then(status=>{if(status.has_phone)markTelegramPhoneLinked();if(status.authenticated&&status.has_profile)boot();else if(status.authenticated){showSignupStep(1);show("register")}else show("auth")}).catch(()=>show("auth"));
}else{
api("/auth/status").then(status=>{if(status.authenticated)boot()}).catch(error=>toast(error.message));
}
