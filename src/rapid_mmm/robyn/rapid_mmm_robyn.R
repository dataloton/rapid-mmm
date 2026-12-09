# Fit a Robyn MMM for rapid-mmm and write what the exporter needs as JSON.
#
#   Rscript rapid_mmm_robyn.R job.json
#
# Called by `rapid-mmm-fit-robyn` (robyn_export.py), which writes job.json:
# the national data as CSV, the variables, hyperparameters, calibration,
# holdout and the spend multipliers. Everything model-specific happens here
# through Robyn's own functions; the shaping into export files happens in
# Python.
#
# Exit codes: 3 Robyn or a needed R package is missing, 4 the installed
# Robyn's API isn't the one this script was written against, 5 nevergrad
# can't be found by reticulate. Errors start with "RAPID_MMM_ERROR:".

fail <- function(code, ...) {
  message("RAPID_MMM_ERROR: ", ...)
  quit(save = "no", status = code)
}

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1) fail(2, "usage: Rscript rapid_mmm_robyn.R job.json")

for (p in c("jsonlite", "Robyn", "reticulate")) {
  if (!requireNamespace(p, quietly = TRUE)) {
    fail(3, sprintf("the R package '%s' is not installed. In R: install.packages(\"Robyn\")", p))
  }
}
job <- jsonlite::fromJSON(args[1], simplifyVector = TRUE, simplifyDataFrame = FALSE)

robyn_version <- as.character(utils::packageVersion("Robyn"))
min_version <- job$min_robyn_version
if (utils::compareVersion(robyn_version, min_version) < 0) {
  fail(4, sprintf("Robyn %s is installed; rapid-mmm needs %s or later", robyn_version, min_version))
}
# Check the arguments this script passes, rather than assume them.
needed <- list(
  robyn_inputs = c("dt_input", "dt_holidays", "date_var", "dep_var", "dep_var_type",
                   "prophet_vars", "prophet_country", "context_vars", "paid_media_spends",
                   "paid_media_vars", "window_start", "window_end", "adstock",
                   "hyperparameters", "calibration_input"),
  robyn_run = c("InputCollect", "iterations", "trials", "ts_validation",
                "add_penalty_factor", "cores", "outputs", "seed", "quiet"),
  robyn_outputs = c("InputCollect", "OutputModels", "pareto_fronts",
                    "calibration_constraint", "clusters", "export", "plot_pareto", "quiet"),
  robyn_response = c("InputCollect", "OutputCollect", "select_model", "metric_name",
                     "metric_value", "date_range", "quiet")
)
for (fn in names(needed)) {
  have <- names(formals(getExportedValue("Robyn", fn)))
  missing <- setdiff(needed[[fn]], have)
  if (length(missing)) {
    fail(4, sprintf("Robyn %s's %s() has no argument(s) %s; this version isn't supported",
                    robyn_version, fn, paste(missing, collapse = ", ")))
  }
}

if (!is.null(job$python) && nzchar(job$python)) {
  reticulate::use_python(job$python, required = TRUE)
}
if (!reticulate::py_module_available("nevergrad")) {
  fail(5, paste("reticulate can't find the Python package nevergrad. Install it",
                "(pip install nevergrad) and pass that Python with --python or RETICULATE_PYTHON"))
}

suppressPackageStartupMessages(library(Robyn))
set.seed(job$seed)

dt <- utils::read.csv(job$data_csv, check.names = FALSE, stringsAsFactors = FALSE)
dt[[job$date_var]] <- as.Date(dt[[job$date_var]])
holidays <- get("dt_prophet_holidays", envir = asNamespace("Robyn"))

hyper <- lapply(job$hyperparameters, function(v) as.numeric(unlist(v)))
cal <- NULL
if (length(job$calibration)) {
  cal <- do.call(rbind, lapply(job$calibration, function(t) data.frame(
    channel = t$channel, liftStartDate = as.Date(t$liftStartDate),
    liftEndDate = as.Date(t$liftEndDate), liftAbs = t$liftAbs, spend = t$spend,
    confidence = t$confidence, metric = job$dep_var, calibration_scope = "immediate",
    stringsAsFactors = FALSE)))
}

input_args <- list(
  dt_input = dt, dt_holidays = holidays, date_var = job$date_var, dep_var = job$dep_var,
  dep_var_type = job$dep_var_type, prophet_vars = unlist(job$prophet_vars),
  prophet_country = job$prophet_country, paid_media_spends = unlist(job$media),
  paid_media_vars = unlist(job$media), window_start = job$window_start,
  window_end = job$window_end, adstock = job$adstock, hyperparameters = hyper,
  calibration_input = cal)
if (length(job$context_vars)) input_args$context_vars <- unlist(job$context_vars)
InputCollect <- do.call(robyn_inputs, input_args)

t0 <- Sys.time()
# quiet = FALSE: Robyn 3.12.1 closes a progress bar it never opened when quiet.
OutputModels <- robyn_run(
  InputCollect = InputCollect, iterations = job$iterations, trials = job$trials,
  ts_validation = isTRUE(job$ts_validation), add_penalty_factor = FALSE,
  cores = job$cores, outputs = FALSE, seed = job$seed, quiet = FALSE)
run_seconds <- as.numeric(Sys.time() - t0, units = "secs")

pareto_fronts <- job$pareto_fronts
if (identical(pareto_fronts, "auto")) {
  OutputCollect <- tryCatch(
    robyn_outputs(InputCollect, OutputModels, pareto_fronts = "auto",
                  calibration_constraint = job$calibration_constraint, clusters = TRUE,
                  export = FALSE, plot_pareto = FALSE, quiet = TRUE),
    error = function(e) {
      message("pareto_fronts = 'auto' failed (", conditionMessage(e), "); using 3 fronts")
      NULL
    })
  if (is.null(OutputCollect)) pareto_fronts <- 3
}
if (!identical(pareto_fronts, "auto")) {
  OutputCollect <- robyn_outputs(
    InputCollect, OutputModels, pareto_fronts = as.integer(pareto_fronts),
    calibration_constraint = job$calibration_constraint, clusters = TRUE,
    export = FALSE, plot_pareto = FALSE, quiet = TRUE)
}

# The selected model: the one named in the config, or Robyn's best cluster
# representative by its own error score (NRMSE, DECOMP.RSSD and lift MAPE).
tops <- as.data.frame(OutputCollect$clusters$models)
if (!is.null(job$select_model) && nzchar(job$select_model)) {
  select_model <- job$select_model
  if (!select_model %in% OutputCollect$allSolutions) {
    fail(2, sprintf("select_model %s is not a Pareto-optimal solution of this run", select_model))
  }
  rule <- "named in the config"
} else {
  select_model <- as.character(tops$solID[which.min(tops$error_score)])
  rule <- "lowest Robyn error_score among the cluster representatives"
}
members <- as.data.frame(OutputCollect$clusters$data)
cluster_id <- members$cluster[members$solID == select_model][1]
cluster_models <- as.character(members$solID[members$cluster == cluster_id])
cluster_models <- unique(c(select_model, setdiff(cluster_models, select_model)))

win <- InputCollect$rollingWindowStartWhich:InputCollect$rollingWindowEndWhich
win_dates <- as.character(InputCollect$dt_input[[job$date_var]][win])
media <- unlist(job$media)
spend <- sapply(media, function(ch) sum(InputCollect$dt_mod[[ch]][win]))

# Robyn's response function at each spend multiplier, for every model in
# the cluster: the window's spend scaled by m, spread over the weeks in
# proportion to historical spend.
# Robyn's own total at current spend (mean_response_total) is kept for the
# selected model, so the export can be checked against it.
curves <- list()
robyn_total_at_current <- list()
for (sol in cluster_models) {
  curves[[sol]] <- list()
  for (ch in media) {
    pts <- lapply(unlist(job$multipliers), function(m) {
      r <- robyn_response(InputCollect = InputCollect, OutputCollect = OutputCollect,
                          select_model = sol, metric_name = ch, metric_value = spend[[ch]] * m,
                          date_range = win_dates, quiet = TRUE)
      if (sol == select_model && m == 1) robyn_total_at_current[[ch]] <<- r$mean_response_total
      c(m, r$sim_mean_response * length(r$date))
    })
    curves[[sol]][[ch]] <- do.call(rbind, pts)
  }
}

agg <- as.data.frame(OutputCollect$xDecompAgg)
decomp <- lapply(cluster_models, function(sol) {
  rows <- agg[agg$solID == sol & agg$rn %in% media, ]
  stats::setNames(as.list(rows$xDecompAgg), rows$rn)
})
names(decomp) <- cluster_models
hyp <- as.data.frame(OutputCollect$resultHypParam)
metric_cols <- intersect(c("rsq_train", "rsq_val", "rsq_test", "nrmse_train", "nrmse_val",
                           "nrmse_test", "nrmse", "decomp.rssd", "mape", "train_size"), names(hyp))
metrics <- as.list(hyp[hyp$solID == select_model, metric_cols][1, ])
vec <- as.data.frame(OutputCollect$xDecompVecCollect)
vec <- vec[vec$solID == select_model, c("ds", "dep_var", "depVarHat")]
calib <- NULL
if (!is.null(OutputCollect$resultCalibration)) {
  rc <- as.data.frame(OutputCollect$resultCalibration)
  rc <- rc[rc$solID == select_model, intersect(c("rn", "liftStart", "liftEnd", "liftAbs",
                                                 "decompAbsScaled", "mape_lift"), names(rc))]
  if (nrow(rc)) {
    rc$liftStart <- as.character(rc$liftStart)
    rc$liftEnd <- as.character(rc$liftEnd)
    calib <- rc
  }
}

out <- list(
  robyn_version = robyn_version,
  r_version = paste(R.version$major, R.version$minor, sep = "."),
  run_seconds = run_seconds,
  iterations = job$iterations, trials = job$trials,
  pareto_fronts = pareto_fronts,
  window = list(start = win_dates[1], end = win_dates[length(win_dates)], n = length(win)),
  select_model = select_model, selection_rule = rule,
  cluster = list(id = cluster_id, models = cluster_models),
  spend = as.list(spend),
  total_outcome = sum(InputCollect$dt_input[[job$dep_var]][win]),
  curves = lapply(curves, function(m) lapply(m, function(x) unname(split(x, row(x))))),
  decomposition = decomp,
  robyn_total_at_current = robyn_total_at_current,
  metrics = metrics,
  convergence = as.list(OutputModels$convergence$conv_msg),
  fitted = list(ds = as.character(vec$ds), actual = vec$dep_var, predicted = vec$depVarHat),
  calibration = calib
)
jsonlite::write_json(out, job$out_json, auto_unbox = TRUE, digits = NA, pretty = TRUE)
if (isTRUE(job$write_robyn_json)) {
  robyn_write(InputCollect, OutputCollect, select_model = select_model, dir = job$model_dir,
              export = TRUE, quiet = TRUE)
}
message("RAPID_MMM_DONE ", job$out_json)
