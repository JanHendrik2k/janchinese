var id;
const DEFAULT_API_URL = "http://127.0.0.1:5002";
const GENERATOR_UNAVAILABLE_MSG = "Generator is unavailable. Please try again later.";
const SERVER_FUCKED_UP_MSG = "Failed to generate sheet. Please enter different configuration or try again later.";

function trimTrailingSlash(url)
{
  return url.replace(/\/+$/, "");
}

function getApiUrl()
{
  var urlParams = new URLSearchParams(window.location.search);
  var apiUrl = urlParams.get("api");
  if ( apiUrl != null && apiUrl.length > 0 ) {
    return trimTrailingSlash(apiUrl);
  }

  if ( window.CWG_API_URL != null && window.CWG_API_URL.length > 0 ) {
    return trimTrailingSlash(window.CWG_API_URL);
  }

  if ( window.location.hostname != null && window.location.hostname.length > 0 ) {
    return "http://" + window.location.hostname + ":5002";
  }

  return DEFAULT_API_URL;
}

function getHomeUrl()
{
  if ( window.location.origin != null && window.location.origin !== "null" ) {
    return window.location.origin;
  }

  return window.location.href;
}

const API_URL = getApiUrl();

function onLoad()
{
  document.getElementById("home_link").href = getHomeUrl();
  var url = API_URL + "/retrieve_count";
  var req = new XMLHttpRequest();
  req.open("GET", url, true);
  req.onload = function (e) {
    if ( req.readyState === 4 ) {
      if ( req.status === 200 ) {
        var response = JSON.parse(req.responseText);
        var count = response["count"];
        var text = "Number of worksheets generated: " + count;
        document.getElementById("worksheets_generated").innerHTML = text;
      }
    }
  }
  req.send(null);
}

function prepareInfosRequest()
{
  document.getElementById("infos_loading").style.display = "inline";
  document.getElementById("infos_error").style.display = "none";
  document.getElementById("infos_warning").style.display = "none";
  document.getElementById("sheet_loading").style.display = "none";
  document.getElementById("sheet_error").style.display = "none";
  document.getElementById("retrieve_error").style.display = "none";
  document.getElementById("characters_table").style.display = "none";
  document.getElementById("words_table").style.display = "none";
  document.getElementById("confirm").style.display = "none";
  document.getElementById("download").style.display = "none";
}

function generateInfos()
{
  prepareInfosRequest();
  var characters = document.getElementById("characters").value;

  var url = API_URL + "/generate_infos?characters=" + encodeURIComponent(characters);
  var req = new XMLHttpRequest();
  req.open("GET", url, true);
  req.onload = function (e) {
    if ( req.readyState === 4 ) {
      if ( req.status === 200 ) {
        var response = JSON.parse(req.responseText);
        onInfosGenerated(response);
      } else {
        showError("infos_error", SERVER_FUCKED_UP_MSG);
      }
      document.getElementById("infos_loading").style.display = "none";
    }
  }
  req.onerror = function (e) {
    document.getElementById("infos_loading").style.display = "none";
    showError("infos_error", GENERATOR_UNAVAILABLE_MSG);
  }
  req.send(null);
}

function uploadPlecoList()
{
  document.getElementById("pleco_file").click();
}

function generatePlecoInfos()
{
  var fileInput = document.getElementById("pleco_file");
  if ( fileInput.files.length == 0 ) {
    return;
  }

  prepareInfosRequest();
  var formData = new FormData();
  formData.append("file", fileInput.files[0]);

  var req = new XMLHttpRequest();
  req.open("POST", API_URL + "/generate_pleco_infos", true);
  req.onload = function (e) {
    if ( req.readyState === 4 ) {
      if ( req.status === 200 ) {
        var response = JSON.parse(req.responseText);
        onInfosGenerated(response);
      } else {
        showError("infos_error", SERVER_FUCKED_UP_MSG);
      }
      document.getElementById("infos_loading").style.display = "none";
    }
  }
  req.onerror = function (e) {
    document.getElementById("infos_loading").style.display = "none";
    showError("infos_error", GENERATOR_UNAVAILABLE_MSG);
  }
  req.send(formData);
  fileInput.value = "";
}

function onInfosGenerated(response)
{
  if ( response.hasOwnProperty("error") )
  {
    showError("infos_error", response["error"]);
    return;
  }
  if ( response.hasOwnProperty("warnings") ) {
    showWarnings(response["warnings"]);
  }
  createCharactersTable(response["characters"]);
  createWordsTable(response["words"]);
  document.getElementById("confirm").style.display = "inline";
  id = response["id"];
}

function createCharactersTable(infos)
{
  var table = '<div class="table-responsive"><table class="table" id="actual_characters_table"><thead><tr><th>Character</th><th>Pinyin</th><th>Definition</th></tr></thead><tbody>';
  for (var i = 0 ; i < infos.length ; i++)
  {
    var row = '<tr><td class="narrow"><input type="text" class="form-control input-lg" value="' + escapeHtmlAttribute(infos[i].character) + '" disabled></td>' +
      '<td class="narrow"><input type="text" id="pinyin' + i + '" class="form-control input-lg" value="' + escapeHtmlAttribute(infos[i].pinyin) + '"></td>' +
      '<td class="wide"><input type="text" id="definition' + i + '" class="form-control input-lg" value="' + escapeHtmlAttribute(infos[i].definition) + '"></td></tr>';
    table += row;
  }
  table += '</tbody></table></div>';
  document.getElementById("characters_table").innerHTML = table;
  document.getElementById("characters_table").style.display = "inline";
}

function createWordsTable(words)
{
  if ( words.length == 0 ) {
    document.getElementById("words_table").innerHTML = "";
    return;
  }

  var table = '<div class="table-responsive"><table class="table" id="actual_words_table"><thead><tr><th>Word</th><th>Definition</th></tr></thead><tbody>';
  for (var i = 0 ; i < words.length ; i++)
  {
    var row = '<tr><td class="narrow"><input type="text" class="form-control input-lg" value="' + escapeHtmlAttribute(words[i].characters) + '" disabled></td>' +
      '<td class="wide"><div class="form-inline"><input type="text" id="word_definition' + i + '" class="form-control input-lg tm-input tm-input-large"></div></td></tr>';
    table += row;
  }
  table += '</tbody></table></div>';
  document.getElementById("words_table").innerHTML = table;
  document.getElementById("words_table").style.display = "inline";

  $(".tm-input").tagsManager();

  for (var wordIndex = 0 ; wordIndex < words.length ; wordIndex++)
  {
    for (var definitionIndex = 0 ; definitionIndex < words[wordIndex].definition.length ; definitionIndex++) {
      if ( words[wordIndex].definition[definitionIndex] != "" ) {
        $("#word_definition" + wordIndex).tagsManager('pushTag', words[wordIndex].definition[definitionIndex]);
      }
    }
  }
}

function generateSheet()
{
  document.getElementById("sheet_error").style.display = "none";
  document.getElementById("download").style.display = "none";
  var title = getWorksheetTitle();
  var guide = document.getElementById("guide").value;
  var strokeOrderColor = document.getElementById("stroke-order-color").value;
  if ( guide == 0 )
    guide = "none";
  else if ( guide == 1 )
    guide = "star";
  else if ( guide == 2 )
    guide = "cross";
  else if ( guide == 3 )
    guide = "cross_star";
  else if ( guide == 4 )
    guide = "character";
  else
  {
    showError("sheet_error", "Invalid guide selected.");
    return;
  }

  if ( strokeOrderColor == 0 )
    strokeOrderColor = "black";
  else if ( strokeOrderColor == 1 )
    strokeOrderColor = "red";
  else if ( strokeOrderColor == 2 )
    strokeOrderColor = "blue";
  else if ( strokeOrderColor == 3 )
    strokeOrderColor = "green";
  else
  {
    showError("sheet_error", "Invalid stroke order color selected.");
    return;
  }

  var payload = {};
  payload["id"] = id;
  payload["guide"] = guide;
  payload["title"] = title;
  payload["stroke_order_color"] = strokeOrderColor;
  appendCharacterParameters(payload);
  appendWordsParameters(payload);

  var req = new XMLHttpRequest();
  req.open("POST", API_URL + "/generate_sheet", true);
  req.setRequestHeader("Content-Type", "application/json");
  req.onload = function (e) {
    if ( req.readyState === 4 ) {
      if ( req.status === 200 ) {
        var response = JSON.parse(req.responseText);
        onSheetGenerated(response);
      } else {
        showError("sheet_error", SERVER_FUCKED_UP_MSG);
      }
      document.getElementById("sheet_loading").style.display = "none";
    }
  }
  req.onerror = function (e) {
    document.getElementById("sheet_loading").style.display = "none";
    showError("sheet_error", GENERATOR_UNAVAILABLE_MSG);
  }
  document.getElementById("sheet_loading").style.display = "inline";
  req.send(JSON.stringify(payload));
}

function appendCharacterParameters(payload) {
  var table = document.getElementById("actual_characters_table");
  if ( table == null ) return;

  var n = table.rows.length - 1;
  for (var i = 0 ; i < n ; i++ )
  {
    var pinyin = document.getElementById("pinyin" + i).value;
    var definition = document.getElementById("definition" + i).value;
    payload["pinyin" + i] = pinyin;
    payload["definition" + i] = definition;
  }
}

function appendWordsParameters(payload) {
  var wt = document.getElementById("actual_words_table");
  if ( wt == null ) return;

  var n = wt.rows.length - 1;
  for (var i = 0 ; i < n ; i++ )
  {
    var tags = $("#word_definition" + i).tagsManager('tags');
    for (var j = 0 ; j < tags.length ; j++ )
    {
      payload["word" + i + "definition" + j] = tags[j];
    }
  }
}

function download(filename, text) {
  var element = document.createElement('a');
  var objectUrl = window.URL.createObjectURL(text);
  element.setAttribute('href', objectUrl);
  element.setAttribute('download', filename);

  element.style.display = 'none';
  document.body.appendChild(element);

  element.click();

  document.body.removeChild(element);
  window.URL.revokeObjectURL(objectUrl);
}

function getWorksheetTitle() {
  return document.getElementById("title").value;
}

function retrieveSheet()
{
  var url = API_URL + "/retrieve_sheet?id=" + encodeURIComponent(id);
  var req = new XMLHttpRequest();
  req.open("GET", url, true);
  req.responseType = "blob";
  req.onload = function (e) {
    if ( req.readyState === 4 ) {
      if ( req.status === 200 ) {
        var response = req.response;

        var filename = getWorksheetTitle();
        if (filename == "") {
          filename = "worksheet";
        }
        filename += ".pdf";

        download(filename, response);
      } else {
        showError("retrieve_error", SERVER_FUCKED_UP_MSG);
      }
    }
  }
  req.onerror = function (e) {
    showError("retrieve_error", GENERATOR_UNAVAILABLE_MSG);
  }
  req.send(null);
}

function onSheetGenerated(response)
{
  if ( response.hasOwnProperty("error") )
  {
    showError("sheet_error", response["error"]);
    return;
  }
  document.getElementById("download").style.display = "inline";
}

function escapeHtml(value)
{
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function escapeHtmlAttribute(value)
{
  return escapeHtml(value);
}

function showWarnings(warnings)
{
  var element = document.getElementById("infos_warning");
  element.style.display = "inline";
  element.innerHTML = "<strong>Warning: </strong>" + warnings.map(escapeHtml).join("<br>");
}

function showError(element, message)
{
  document.getElementById(element).style.display = "inline";
  document.getElementById(element).innerHTML = "<strong>Error: </strong>" + escapeHtml(message);
}
