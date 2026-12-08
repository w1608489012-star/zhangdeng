const fs = require("fs")
const vm = require("vm")
const sourcePath = process.argv[2]
const source = fs.readFileSync(sourcePath, "utf8").replace(/^\.pragma library\s*/m, "")
const context = {}
vm.createContext(context)
vm.runInContext(source, context, { filename: sourcePath })

const before = context.fromIso("2026-03-08T06:30:00Z", true)
const after = context.fromIso("2026-03-08T07:30:00Z", true)
const invalid = context.fromIso("2026-03-08T02:30:00", true)
const results = {
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  beforeSpringForward: before,
  afterSpringForward: after,
  invalidWithoutZone: invalid,
  zeroEpoch: context.fromEpochSeconds(0, true),
  expected: {
    beforeSpringForward: "2026-03-08 01:30",
    afterSpringForward: "2026-03-08 03:30",
    invalidWithoutZone: "时间待核对"
  }
}
if (results.timezone !== "America/New_York"
    || before !== results.expected.beforeSpringForward
    || after !== results.expected.afterSpringForward
    || invalid !== results.expected.invalidWithoutZone
    || results.zeroEpoch === "时间待核对") {
  console.error(JSON.stringify(results, null, 2))
  process.exit(1)
}
console.log(JSON.stringify(results, null, 2))
