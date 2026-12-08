.pragma library

function _pad(value) {
    return value < 10 ? "0" + value : String(value)
}

function fromMilliseconds(milliseconds, includeDate) {
    const date = new Date(milliseconds)
    if (!isFinite(date.getTime()))
        return "时间待核对"
    const time = _pad(date.getHours()) + ":" + _pad(date.getMinutes())
    return includeDate
        ? date.getFullYear() + "-" + _pad(date.getMonth() + 1) + "-" + _pad(date.getDate()) + " " + time
        : _pad(date.getMonth() + 1) + "-" + _pad(date.getDate()) + " " + time
}

function fromEpochSeconds(seconds, includeDate) {
    const value = Number(seconds)
    return isFinite(value) ? fromMilliseconds(value * 1000, includeDate) : "时间待核对"
}

function fromIso(value, includeDate) {
    const milliseconds = Date.parse(String(value || ""))
    return isFinite(milliseconds) ? fromMilliseconds(milliseconds, includeDate) : "时间待核对"
}
