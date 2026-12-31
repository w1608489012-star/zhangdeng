.pragma library

function _pad(value) {
    return value < 10 ? "0" + value : String(value)
}

function _numericTimestamp(value) {
    if (typeof value === "number")
        return value
    if (typeof value !== "string" || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(value.trim()))
        return NaN
    return Number(value)
}

function fromMilliseconds(milliseconds, includeDate) {
    if (milliseconds === undefined || milliseconds === null
            || (typeof milliseconds === "string" && milliseconds.trim().length === 0))
        return "时间待核对"
    const value = _numericTimestamp(milliseconds)
    if (!isFinite(value))
        return "时间待核对"
    const date = new Date(value)
    if (!isFinite(date.getTime()))
        return "时间待核对"
    const time = _pad(date.getHours()) + ":" + _pad(date.getMinutes())
    return includeDate
        ? date.getFullYear() + "-" + _pad(date.getMonth() + 1) + "-" + _pad(date.getDate()) + " " + time
        : _pad(date.getMonth() + 1) + "-" + _pad(date.getDate()) + " " + time
}

function fromEpochSeconds(seconds, includeDate) {
    if (seconds === undefined || seconds === null
            || (typeof seconds === "string" && seconds.trim().length === 0))
        return "时间待核对"
    const value = _numericTimestamp(seconds)
    return isFinite(value) ? fromMilliseconds(value * 1000, includeDate) : "时间待核对"
}

function fromIso(value, includeDate) {
    if (value === undefined || value === null
            || (typeof value === "string" && value.trim().length === 0))
        return "时间待核对"
    const raw = String(value).trim()
    const isoWithZone = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/i
    const parts = raw.match(isoWithZone)
    if (!parts)
        return "时间待核对"
    const year = Number(parts[1])
    const month = Number(parts[2])
    const day = Number(parts[3])
    const hour = Number(parts[4])
    const minute = Number(parts[5])
    const second = Number(parts[6])
    const calendar = new Date(0)
    calendar.setUTCFullYear(year, month - 1, day)
    calendar.setUTCHours(0, 0, 0, 0)
    if (month < 1 || month > 12 || calendar.getUTCFullYear() !== year
            || calendar.getUTCMonth() !== month - 1 || calendar.getUTCDate() !== day
            || hour > 23 || minute > 59 || second > 59)
        return "时间待核对"
    const zone = raw.slice(-6)
    if (/^[+-]/.test(zone)) {
        const offsetHours = Number(zone.slice(1, 3))
        const offsetMinutes = Number(zone.slice(4, 6))
        if (offsetMinutes > 59 || offsetHours > 14 || (offsetHours === 14 && offsetMinutes !== 0))
            return "时间待核对"
    }
    const milliseconds = Date.parse(raw)
    return isFinite(milliseconds) ? fromMilliseconds(milliseconds, includeDate) : "时间待核对"
}
