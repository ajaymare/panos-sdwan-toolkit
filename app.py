"""PAN-OS SD-WAN Configuration Parser — Flask App."""
import json
import os
import signal
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile

import requests
import urllib3
from flask import Flask, render_template, request, send_file, jsonify, Response

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

import config as app_config
from parsers import config_detector, registry
from parsers.base import FeatureResult
from report import excel_generator
from report.html_dashboard import generate_dashboard_fragment
from report.masker import mask_results
from report.migration_dashboard import generate_migration_dashboard_fragment
from scm.terraform_generator import generate_terraform_zip
from scm.mapper import map_results
from scm.migration_report import generate_migration_report
from sizing.calculator import calculate_sizing
from sizing.html_dashboard import generate_sizing_dashboard
from sizing.excel_report import generate_sizing_report
from sizing.rag.retrieval import get_docs_for_sizing_result
from sizing.rag.refresh import auto_refresh_if_stale, refresh_datasheets, get_status as rag_status
from poc.generator import generate_poc_zip, generate_poc_terraform_zip, build_inputs_from_wizard
from poc.html_dashboard import generate_poc_dashboard
from architecture.generator import generate_architecture_doc, summary_html as architecture_summary_html
from advisor.engine import generate_recommendation
from advisor.html_dashboard import generate_advisor_dashboard
from advisor.excel_report import generate_advisor_report
from comparison.engine import compare_vendors
from comparison.html_dashboard import generate_comparison_dashboard
from comparison.excel_report import generate_comparison_report
from vendor_knowledge.schema import list_vendors as list_vendor_knowledge

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = app_config.MAX_CONTENT_LENGTH

# Auto-refresh PA datasheets in background on startup (non-blocking)
import threading
def _background_rag_init():
    import logging
    logger = logging.getLogger(__name__)
    try:
        auto_refresh_if_stale(max_age_days=30)
    except Exception as e:
        logger.warning("Background RAG init failed (non-fatal): %s", e)

threading.Thread(target=_background_rag_init, daemon=True).start()

# In-memory session cache for parsed results (for Ansible generation)
# Key: session_id, Value: {'configs_data': [...], 'timestamp': float}
_session_cache: dict[str, dict] = {}
_SESSION_TTL = 1800  # 30 minutes


def _cache_cleanup():
    """Remove expired session cache entries."""
    now = time.time()
    expired = [k for k, v in _session_cache.items() if now - v['timestamp'] > _SESSION_TTL]
    for k in expired:
        del _session_cache[k]

# SD-WAN features that are managed by Panorama (not present in NGFW exports)
_PANORAMA_SDWAN_FEATURES = {
    'SD-WAN Interface Profiles', 'App-ID Steering', 'Path Quality Metrics',
    'Bandwidth Monitoring', 'Probe Idle Time', 'Failback Hold Time',
    'Link Remediation (FEC)', 'Packet Duplication',
    'VPN Automation', 'Topology Configured',
    'Hub Capacity', 'Prisma Access Hub',
    'Sub-Second Failover',
    'ADEM Integration', 'SD-WAN Reporting',
    'ZTP Support',
    'BGP AS Control', 'BGP Private AS', 'BGP Security Rule',
    'Multi-VR Support',
    'SD-WAN Security Rules', 'SD-WAN NAT Policies',
    'Custom Applications', 'Template/Stack Mapping',
    'Log Collection',
}


@app.route('/')
def index():
    error = request.args.get('error')
    return render_template('index.html', error=error)


def _extract_versions(xml_root):
    """Extract PAN-OS and SD-WAN plugin versions from XML config."""
    panos_version = xml_root.get('version', '')
    detail_version = xml_root.get('detail-version', '')

    # SD-WAN plugin version: plugins/sd_wan/@version
    sdwan_version = ''
    for path in ['devices/entry/plugins/sd_wan', 'plugins/sd_wan']:
        node = xml_root.find(path)
        if node is not None:
            sdwan_version = node.get('version', '')
            break

    return {
        'panos_version': panos_version,
        'detail_version': detail_version,
        'sdwan_version': sdwan_version,
    }


def _make_session_dir():
    """Create a unique per-request directory for report files."""
    session_id = uuid.uuid4().hex[:12]
    session_dir = os.path.join(app_config.REPORT_DIR, session_id)
    os.makedirs(session_dir, exist_ok=True)
    return session_id, session_dir


def _parse_single_xml(file_stream, filename):
    """Parse a single XML file and return results dict."""
    try:
        tree = ET.parse(file_stream)
        xml_root = tree.getroot()
    except ET.ParseError as e:
        raise ValueError(f'Invalid XML in {filename}: {e}')

    config_type = config_detector.get_config_type(xml_root)
    containers = config_detector.detect(xml_root)
    versions = _extract_versions(xml_root)
    panorama_managed = config_detector.is_panorama_managed(xml_root)
    serial = config_detector.get_device_serial(xml_root)

    if not containers:
        raise ValueError(f'No configuration containers found in {filename}')

    all_results = []
    parser_classes = registry.get_parsers()
    for parser_cls in parser_classes:
        parser = parser_cls()
        try:
            results = parser.extract(xml_root, containers)
            all_results.extend(results)
        except Exception as e:
            all_results.append(FeatureResult(
                feature_name=parser.FEATURE_NAME,
                enabled=False,
                summary=f'Parse error: {e}',
                source='Error',
            ))

    return {
        'filename': filename,
        'config_type': config_type,
        'results': all_results,
        'versions': versions,
        'panorama_managed': panorama_managed,
        'serial': serial,
    }


def _mark_panorama_managed(results):
    """Mark disabled SD-WAN features as Panorama-Managed for managed NGFWs."""
    for r in results:
        if not r.enabled and r.feature_name in _PANORAMA_SDWAN_FEATURES:
            r.summary = 'Panorama-Managed'
    return results


def _correlate_with_panorama(ngfw_cfg, panorama_cfg):
    """Enrich NGFW results with Panorama's SD-WAN features.

    For each SD-WAN feature that shows 'Not configured' on the NGFW,
    copy the enabled result from Panorama if available.
    """
    # Build lookup of Panorama's enabled features
    panorama_features = {}
    for r in panorama_cfg['results']:
        if r.enabled and r.feature_name in _PANORAMA_SDWAN_FEATURES:
            if r.feature_name not in panorama_features:
                panorama_features[r.feature_name] = r

    enriched = []
    for r in ngfw_cfg['results']:
        if not r.enabled and r.feature_name in panorama_features:
            # Copy Panorama result, attribute source
            pr = panorama_features[r.feature_name]
            enriched_result = FeatureResult(
                feature_name=pr.feature_name,
                enabled=True,
                summary=pr.summary,
                columns=pr.columns,
                rows=pr.rows,
                source=f'Panorama → {ngfw_cfg["filename"]}',
            )
            enriched.append(enriched_result)
        else:
            enriched.append(r)

    # Copy Panorama's SD-WAN plugin version to NGFW if missing
    ngfw_versions = ngfw_cfg.get('versions') or {}
    pan_versions = panorama_cfg.get('versions') or {}
    if not ngfw_versions.get('sdwan_version') and pan_versions.get('sdwan_version'):
        ngfw_versions['sdwan_version'] = pan_versions['sdwan_version']
        ngfw_cfg['versions'] = ngfw_versions

    ngfw_cfg['results'] = enriched


def _apply_panorama_correlation(configs_data):
    """Apply Panorama correlation to all Panorama-managed NGFWs.

    If a Panorama config is present: correlate NGFW features with Panorama results.
    If no Panorama config: mark SD-WAN features as 'Panorama-Managed'.
    """
    panorama_cfgs = [c for c in configs_data if c['config_type'] == 'panorama']
    ngfw_cfgs = [c for c in configs_data if c['config_type'] == 'ngfw']

    panorama_cfg = panorama_cfgs[0] if panorama_cfgs else None

    for ngfw in ngfw_cfgs:
        if not ngfw.get('panorama_managed'):
            continue

        if panorama_cfg:
            _correlate_with_panorama(ngfw, panorama_cfg)
        else:
            _mark_panorama_managed(ngfw['results'])


@app.route('/parse', methods=['POST'])
def parse():
    try:
        # Create isolated session directory for this request
        session_id, session_dir = _make_session_dir()

        files = request.files.getlist('config_files')
        if not files or all(f.filename == '' for f in files):
            return jsonify({'error': 'No file selected'}), 400

        configs_data = []
        for f in files:
            if f.filename == '':
                continue
            display_name = os.path.splitext(f.filename)[0]
            config_data = _parse_single_xml(f.stream, display_name)
            configs_data.append(config_data)

        if not configs_data:
            return jsonify({'error': 'No valid files uploaded'}), 400

        # Correlate Panorama-managed NGFWs with Panorama config
        _apply_panorama_correlation(configs_data)

        # Apply masking if requested
        mask_categories = request.form.getlist('mask_categories')
        if mask_categories:
            for cfg in configs_data:
                cfg['results'] = mask_results(cfg['results'], mask_categories)

        if len(configs_data) == 1:
            excel_path = excel_generator.generate(
                configs_data[0]['results'],
                configs_data[0]['config_type'],
                versions=configs_data[0].get('versions'),
                output_dir=session_dir,
                filename=configs_data[0]['filename'],
                serial=configs_data[0].get('serial'),
            )
        else:
            excel_path = excel_generator.generate_comparison(
                configs_data, output_dir=session_dir,
            )

        # Generate dashboard HTML fragment
        dashboard_html = generate_dashboard_fragment(configs_data)

        # Cache parsed results for Ansible generation and agent context
        _cache_cleanup()
        from report.scorer import score_configs
        scorer_output = score_configs(configs_data)
        _session_cache[session_id] = {
            'configs_data': configs_data,
            'scorer': scorer_output,
            'timestamp': time.time(),
        }

        # Return JSON with dashboard HTML and scoped Excel download URL
        excel_filename = os.path.basename(excel_path)
        return jsonify({
            'dashboard_html': dashboard_html,
            'excel_url': f'/download/{session_id}/{excel_filename}',
            'excel_filename': excel_filename,
            'session_id': session_id,
        })

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/download/<session_id>/<filename>')
def download(session_id, filename):
    """Serve an Excel report file scoped to a session directory."""
    # Prevent path traversal
    if '..' in session_id or '..' in filename or '/' in session_id:
        return 'Invalid request', 400

    filepath = os.path.join(app_config.REPORT_DIR, session_id, filename)
    if not os.path.exists(filepath):
        return 'File not found or expired', 404

    if filename.endswith('.zip'):
        mimetype = 'application/zip'
    elif filename.endswith('.docx'):
        mimetype = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    else:
        mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename,
        mimetype=mimetype,
    )


@app.route('/parse-migration', methods=['POST'])
def parse_migration():
    """Parse XML configs and generate SCM migration analysis dashboard + Ansible ZIP."""
    try:
        session_id, session_dir = _make_session_dir()

        files = request.files.getlist('config_files')
        if not files or all(f.filename == '' for f in files):
            return jsonify({'error': 'No file selected'}), 400

        configs_data = []
        for f in files:
            if f.filename == '':
                continue
            display_name = os.path.splitext(f.filename)[0]
            config_data = _parse_single_xml(f.stream, display_name)
            configs_data.append(config_data)

        if not configs_data:
            return jsonify({'error': 'No valid files uploaded'}), 400

        _apply_panorama_correlation(configs_data)

        # Collect all results
        all_results = []
        for cfg in configs_data:
            all_results.extend(cfg['results'])

        # Get selected SCM features from form
        selected_features = request.form.getlist('scm_features')
        if not selected_features:
            selected_features = None

        # Get optional SCM credentials from form
        credentials = None
        cid = request.form.get('scm_client_id', '').strip()
        csec = request.form.get('scm_client_secret', '').strip()
        ctsg = request.form.get('scm_tsg_id', '').strip()
        chost = request.form.get('scm_host', '').strip()
        cauth = request.form.get('scm_auth_url', '').strip()
        if cid or csec or ctsg:
            credentials = {'client_id': cid, 'client_secret': csec, 'tsg_id': ctsg}
            if chost:
                credentials['host'] = chost
            if cauth:
                credentials['auth_url'] = cauth

        # Map results to SCM payloads
        mapped = map_results(all_results)
        if selected_features is not None:
            mapped_filtered = {k: v for k, v in mapped.items() if k in selected_features}
        else:
            mapped_filtered = mapped

        # Generate Terraform ZIP
        tf_zip_path = generate_terraform_zip(
            all_results, session_dir,
            selected_features=selected_features,
            credentials=credentials,
        )
        tf_zip_filename = os.path.basename(tf_zip_path)

        # Extract Terraform files for in-tool execution
        tf_project_dir = os.path.join(session_dir, 'terraform')
        with zipfile.ZipFile(tf_zip_path, 'r') as zf:
            zf.extractall(tf_project_dir)
        # The ZIP has a top-level scm-terraform/ prefix
        tf_root = os.path.join(tf_project_dir, 'scm-terraform')

        # Generate migration report Excel
        report_bytes = generate_migration_report(
            all_results, selected_features=selected_features, mapped=mapped_filtered,
        )
        report_filename = 'SCM_Migration_Report.xlsx'
        report_path = os.path.join(session_dir, report_filename)
        with open(report_path, 'wb') as rf:
            rf.write(report_bytes)

        # Generate migration dashboard HTML
        dashboard_html = generate_migration_dashboard_fragment(
            all_results,
            selected_features=selected_features,
            mapped=mapped_filtered,
            configs_data=configs_data,
        )

        # Cache for later use (including terraform path for execution)
        _cache_cleanup()
        _session_cache[session_id] = {
            'configs_data': configs_data,
            'tf_root': tf_root,
            'timestamp': time.time(),
        }

        return jsonify({
            'dashboard_html': dashboard_html,
            'terraform_url': f'/download-terraform/{session_id}/{tf_zip_filename}',
            'terraform_filename': tf_zip_filename,
            'excel_url': f'/download/{session_id}/{report_filename}',
            'excel_filename': report_filename,
            'session_id': session_id,
        })

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/download-terraform/<session_id>/<filename>')
def download_terraform(session_id, filename):
    """Serve a Terraform ZIP file scoped to a session directory."""
    if '..' in session_id or '..' in filename or '/' in session_id:
        return 'Invalid request', 400

    filepath = os.path.join(app_config.REPORT_DIR, session_id, filename)
    if not os.path.exists(filepath):
        return 'File not found or expired', 404

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename,
        mimetype='application/zip',
    )


def _get_tf_root(session_id: str) -> str | None:
    """Resolve Terraform project root directory for a session."""
    tf_root = os.path.join(app_config.REPORT_DIR, session_id, 'terraform', 'scm-terraform')
    if os.path.isdir(tf_root):
        return tf_root
    cached = _session_cache.get(session_id)
    if cached and 'tf_root' in cached and os.path.isdir(cached['tf_root']):
        return cached['tf_root']
    return None


@app.route('/tf-file-list/<session_id>')
def tf_file_list(session_id):
    """List Terraform files for a session."""
    if '..' in session_id or '/' in session_id:
        return jsonify({'error': 'Invalid session'}), 400

    tf_root = _get_tf_root(session_id)
    if not tf_root:
        return jsonify({'error': 'Session expired. Please re-upload your config.'}), 404

    tf_files = sorted(
        f for f in os.listdir(tf_root)
        if f.endswith('.tf') and not f.startswith('.')
    )
    return jsonify({'files': tf_files})


@app.route('/run-terraform/<session_id>', methods=['POST'])
def run_terraform(session_id):
    """Run terraform init/plan/apply and stream output via SSE."""
    if '..' in session_id or '/' in session_id:
        return jsonify({'error': 'Invalid session'}), 400

    tf_root = _get_tf_root(session_id)
    if not tf_root:
        return jsonify({'error': 'Session expired. Please re-upload your config.'}), 404

    cached = _session_cache.get(session_id) or {}

    data = request.get_json(force=True)
    action = data.get('action', 'plan')  # init, plan, apply, destroy
    creds = data.get('credentials', {})

    if action not in ('init', 'plan', 'apply', 'destroy'):
        return jsonify({'error': f'Invalid action: {action}'}), 400

    # Validate credentials for plan/apply/destroy
    client_id = creds.get('client_id', '').strip()
    client_secret = creds.get('client_secret', '').strip()
    tsg_id = creds.get('tsg_id', '').strip()

    if action != 'init' and (not client_id or not client_secret or not tsg_id):
        return jsonify({'error': 'All SCM credentials (Client ID, Client Secret, TSG ID) are required.'}), 400

    # Write credentials to terraform.tfvars
    if client_id and client_secret and tsg_id:
        scm_host = creds.get('host', '').strip() or 'api.sase.paloaltonetworks.com'
        # Strip protocol and trailing slash — provider expects bare hostname
        scm_host = scm_host.replace('https://', '').replace('http://', '').rstrip('/')
        scm_auth_url = creds.get('auth_url', '').strip() or 'https://auth.apps.paloaltonetworks.com/auth/v1/oauth2/access_token'
        tfvars_path = os.path.join(tf_root, 'terraform.tfvars')
        with open(tfvars_path, 'w') as vf:
            vf.write(f'scm_host          = "{scm_host}"\n')
            vf.write(f'scm_auth_url      = "{scm_auth_url}"\n')
            vf.write(f'scm_client_id     = "{client_id}"\n')
            vf.write(f'scm_client_secret = "{client_secret}"\n')
            vf.write(f'scm_tsg_id        = "{tsg_id}"\n')

    # Build terraform command
    if action == 'init':
        cmd = ['terraform', 'init']
    elif action == 'plan':
        cmd = ['terraform', 'plan', '-no-color']
    elif action == 'apply':
        cmd = ['terraform', 'apply', '-auto-approve', '-no-color']
    elif action == 'destroy':
        cmd = ['terraform', 'destroy', '-auto-approve', '-no-color']

    def generate():
        """SSE generator that runs terraform and streams output."""
        yield f'event: tf_start\ndata: {json.dumps({"action": action})}\n\n'

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=tf_root,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env={**os.environ, 'TF_IN_AUTOMATION': 'true'},
            )
            cached['process'] = proc

            for line in iter(proc.stdout.readline, ''):
                escaped = json.dumps(line.rstrip('\n'))
                yield f'data: {escaped}\n\n'

            proc.wait()
            exit_code = proc.returncode

            yield f'event: tf_end\ndata: {json.dumps({"action": action, "exit_code": exit_code})}\n\n'

        except FileNotFoundError:
            yield f'data: {json.dumps("ERROR: terraform not found. Please install Terraform.")}\n\n'
            yield f'event: done\ndata: {json.dumps({"exit_code": 127})}\n\n'
            return
        except Exception as e:
            yield f'data: {json.dumps(f"ERROR: {str(e)}")}\n\n'
            yield f'event: done\ndata: {json.dumps({"exit_code": 1})}\n\n'
            return
        finally:
            cached.pop('process', None)

        yield f'event: done\ndata: {json.dumps({"exit_code": exit_code})}\n\n'

    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.route('/stop-terraform/<session_id>', methods=['POST'])
def stop_terraform(session_id):
    """Stop a running Terraform process."""
    if '..' in session_id or '/' in session_id:
        return jsonify({'error': 'Invalid session'}), 400

    cached = _session_cache.get(session_id)
    if not cached:
        return jsonify({'error': 'Session not found'}), 404

    proc = cached.get('process')
    if proc and proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        return jsonify({'stopped': True})

    return jsonify({'stopped': False, 'message': 'No running process'})


@app.route('/refresh-datasheets', methods=['POST'])
def refresh_docs():
    """Manually trigger re-fetch of all PA datasheets."""
    try:
        result = refresh_datasheets()
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/datasheet-status')
def datasheet_status():
    """Return current datasheet ingestion status."""
    try:
        return jsonify(rag_status())
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/calculate-sizing', methods=['POST'])
def sizing():
    """Calculate PA firewall sizing recommendation for SD-WAN deployment."""
    try:
        session_id, session_dir = _make_session_dir()

        inputs = {
            'num_hubs': int(request.form.get('num_hubs', 1)),
            'num_branches': int(request.form.get('num_branches', 1)),
            'hub_public_isps': int(request.form.get('hub_public_isps', 1)),
            'hub_private_isps': int(request.form.get('hub_private_isps', 0)),
            'branch_public_isps': int(request.form.get('branch_public_isps', 1)),
            'branch_private_isps': int(request.form.get('branch_private_isps', 0)),
            'hub_bandwidth_mbps': int(request.form.get('hub_bandwidth_mbps', 1000)),
            'branch_bandwidth_mbps': int(request.form.get('branch_bandwidth_mbps', 100)),
            'topology': request.form.get('topology', 'hub-spoke'),
            'threat_prevention': request.form.get('threat_prevention') == 'yes',
            'ssl_decryption': request.form.get('ssl_decryption') == 'yes',
            'url_filtering': request.form.get('url_filtering') == 'yes',
            'wildfire': request.form.get('wildfire') == 'yes',
            'dns_security': request.form.get('dns_security') == 'yes',
            'hub_ha': request.form.get('hub_ha') == 'yes',
            'branch_ha_count': int(request.form.get('branch_ha_count', 0)),
            'vm_series': request.form.get('vm_series') == 'yes',
        }

        result = calculate_sizing(inputs)

        # Retrieve relevant datasheet snippets for recommended models
        doc_refs = get_docs_for_sizing_result(result)
        result['doc_references'] = doc_refs

        dashboard_html = generate_sizing_dashboard(result)
        excel_path = generate_sizing_report(result, output_dir=session_dir)
        excel_filename = os.path.basename(excel_path)

        # Cache sizing result for agent context
        _cache_cleanup()
        _session_cache[session_id] = {
            'sizing_result': result,
            'timestamp': time.time(),
        }

        return jsonify({
            'dashboard_html': dashboard_html,
            'excel_url': f'/download/{session_id}/{excel_filename}',
            'excel_filename': excel_filename,
            'session_id': session_id,
        })

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/model-specs')
def model_specs():
    """Return specs for all PA models (used for device comparison UI)."""
    from sizing.models import PA_MODELS, VM_MODELS
    all_models = {}
    for name, specs in PA_MODELS.items():
        all_models[name] = {k: v for k, v in specs.items() if k != 'sdwan_supported'}
    for name, specs in VM_MODELS.items():
        all_models[name] = {k: v for k, v in specs.items() if k != 'sdwan_supported'}
    return jsonify(all_models)


def _safe_int(value, default: int) -> int:
    """Convert value to int, returning default if empty or invalid."""
    if not value or not str(value).strip():
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


@app.route('/generate-poc', methods=['POST'])
def poc_config():
    """Generate Ansible playbooks or Terraform HCL for SD-WAN POC deployment via wizard."""
    try:
        session_id, session_dir = _make_session_dir()

        target = request.form.get('target', 'panorama').strip().lower()

        answers = {
            'panorama_ip': request.form.get('panorama_ip', '').strip(),
            'hub_count': _safe_int(request.form.get('hub_count'), 1),
            'branch_count': _safe_int(request.form.get('branch_count'), 2),
            'wan_type': request.form.get('wan_type', 'internet'),
            'bandwidth': _safe_int(request.form.get('bandwidth'), 100),
        }

        inputs = build_inputs_from_wizard(answers)

        if target == 'scm':
            scm_folder = request.form.get('scm_folder', '').strip() or 'Remote Networks'
            inputs['scm_folder'] = scm_folder
            zip_path, summary = generate_poc_terraform_zip(inputs, session_dir)
        else:
            zip_path, summary = generate_poc_zip(inputs, session_dir)

        zip_filename = os.path.basename(zip_path)
        dashboard_html = generate_poc_dashboard(inputs, summary)

        return jsonify({
            'dashboard_html': dashboard_html,
            'poc_url': f'/download/{session_id}/{zip_filename}',
            'poc_filename': zip_filename,
            'session_id': session_id,
        })

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/generate-architecture', methods=['POST'])
def architecture_doc():
    """Generate a customer-ready PAN-OS SD-WAN solution architecture document (.docx)."""
    try:
        answers = request.get_json(silent=True)
        if not isinstance(answers, dict):
            return jsonify({'error': 'Expected a JSON object of answers'}), 400
        session_id, session_dir = _make_session_dir()
        doc_path, summary = generate_architecture_doc(answers, session_dir)
        return jsonify({
            'dashboard_html': architecture_summary_html(summary),
            'doc_url': f'/download/{session_id}/{os.path.basename(doc_path)}',
            'doc_filename': os.path.basename(doc_path),
            'session_id': session_id,
        })
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/advisor-recommend', methods=['POST'])
def advisor_recommend():
    """Run SD-WAN Advisor recommendation engine."""
    try:
        session_id, session_dir = _make_session_dir()

        inputs = {
            'existing_pa': request.form.get('existing_pa', 'no'),
            'branch_count': request.form.get('branch_count', '11-50'),
            'hub_count': request.form.get('hub_count', '1'),
            'security': request.form.get('security', 'full_ngfw'),
            'management': request.form.get('management', 'no_preference'),
            'wan_architecture': request.form.get('wan_architecture', 'hybrid_mpls_internet'),
            'app_mix': request.form.get('app_mix', 'mixed'),
            'remote_workforce': request.form.get('remote_workforce', 'minimal'),
            'it_staffing': request.form.get('it_staffing', 'small_team'),
            'compliance': request.form.get('compliance', 'none'),
            'timeline': request.form.get('timeline', '3_6_months'),
            'budget_model': request.form.get('budget_model', 'blended'),
            'existing_sdwan': request.form.get('existing_sdwan', 'none'),
            'priorities': request.form.getlist('priorities'),
        }

        result = generate_recommendation(inputs)
        dashboard_html = generate_advisor_dashboard(result)
        excel_path = generate_advisor_report(result, output_dir=session_dir)
        excel_filename = os.path.basename(excel_path)

        # Cache advisor result for agent context
        _cache_cleanup()
        _session_cache[session_id] = {
            'advisor_result': result,
            'timestamp': time.time(),
        }

        return jsonify({
            'dashboard_html': dashboard_html,
            'excel_url': f'/download/{session_id}/{excel_filename}',
            'excel_filename': excel_filename,
            'session_id': session_id,
        })

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/list-vendors', methods=['GET'])
def list_vendors_route():
    """Return available vendor knowledge base files."""
    try:
        return jsonify({'vendors': list_vendor_knowledge()})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/compare-vendors', methods=['POST'])
def compare_vendors_route():
    """Run vendor comparison and return dashboard + Excel."""
    try:
        data = request.get_json()
        # Support both new list format and legacy vendor_a/vendor_b
        vendors = data.get('vendors')
        if not vendors:
            vendor_a = data.get('vendor_a')
            vendor_b = data.get('vendor_b')
            if vendor_a and vendor_b:
                vendors = [vendor_a, vendor_b]
        focus = data.get('focus_categories')

        if not vendors or len(vendors) < 2:
            return jsonify({'error': 'At least 2 vendors are required'}), 400

        result = compare_vendors(vendors, focus)
        session_id, session_dir = _make_session_dir()
        dashboard_html = generate_comparison_dashboard(result)
        excel_path = generate_comparison_report(result, session_dir)
        excel_filename = os.path.basename(excel_path)

        # Cache comparison result for agent context
        _cache_cleanup()
        _session_cache[session_id] = {
            'comparison_result': result,
            'timestamp': time.time(),
        }

        return jsonify({
            'dashboard_html': dashboard_html,
            'excel_url': f'/download/{session_id}/{excel_filename}',
            'excel_filename': excel_filename,
            'session_id': session_id,
        })

    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Unexpected error: {e}'}), 500


@app.route('/refresh-vendor-docs', methods=['POST'])
def refresh_vendor_docs_route():
    """Manually trigger a vendor documentation refresh."""
    try:
        from vendor_knowledge.refresh import refresh_vendor_docs
        result = refresh_vendor_docs()
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/vendor-doc-status', methods=['GET'])
def vendor_doc_status_route():
    """Return vendor knowledge base status."""
    try:
        from vendor_knowledge.refresh import get_vendor_doc_status
        return jsonify(get_vendor_doc_status())
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ── XML API Proxy Routes ─────────────────────────────────────────────

@app.route('/api-proxy', methods=['POST'])
def api_proxy():
    """Proxy XML API requests to PAN-OS devices (avoids CORS)."""
    try:
        data = request.get_json()
        host = data.get('host', '').strip()
        api_key = data.get('api_key', '').strip()
        api_url = data.get('api_url', '').strip()

        if not host or not api_key or not api_url:
            return jsonify({'error': 'host, api_key, and api_url are required'}), 400

        url = f'https://{host}/api/?{api_url}&key={api_key}'
        start = time.time()
        resp = requests.get(url, verify=False, timeout=30)
        elapsed = round((time.time() - start) * 1000)

        return jsonify({
            'status': resp.status_code,
            'body': resp.text,
            'elapsed_ms': elapsed,
        })
    except requests.exceptions.ConnectTimeout:
        return jsonify({'error': 'Connection timed out — check hostname/IP'}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({'error': 'Cannot connect — check hostname/IP and network'}), 502
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api-proxy/test-connection', methods=['POST'])
def api_proxy_test():
    """Test connection to a PAN-OS device — returns hostname + version."""
    try:
        data = request.get_json()
        host = data.get('host', '').strip()
        api_key = data.get('api_key', '').strip()

        if not host or not api_key:
            return jsonify({'error': 'host and api_key are required'}), 400

        cmd = '<show><system><info></info></system></show>'
        url = f'https://{host}/api/?type=op&cmd={cmd}&key={api_key}'
        start = time.time()
        resp = requests.get(url, verify=False, timeout=15)
        elapsed = round((time.time() - start) * 1000)

        root = ET.fromstring(resp.text)
        status = root.get('status', 'error')
        if status != 'success':
            msg = root.findtext('.//msg') or root.findtext('.//line') or 'Authentication failed'
            return jsonify({'error': msg}), 401

        result = root.find('.//result')
        hostname = result.findtext('hostname', 'Unknown') if result is not None else 'Unknown'
        model = result.findtext('model', '') if result is not None else ''
        version = result.findtext('sw-version', '') if result is not None else ''
        serial = result.findtext('serial', '') if result is not None else ''

        return jsonify({
            'status': 'success',
            'hostname': hostname,
            'model': model,
            'version': version,
            'serial': serial,
            'elapsed_ms': elapsed,
        })
    except requests.exceptions.ConnectTimeout:
        return jsonify({'error': 'Connection timed out — check hostname/IP'}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({'error': 'Cannot connect — check hostname/IP and network'}), 502
    except ET.ParseError:
        return jsonify({'error': 'Invalid response from device'}), 502
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ── AI Agent Routes ──────────────────────────────────────────────────

_TOOL_CONTEXT_KEYS = {
    'sizing': 'sizing_result',
    'advisor': 'advisor_result',
    'compare': 'comparison_result',
    'report': None,  # uses configs_data + scorer
}


def _get_agent_context(tool: str, session_id: str) -> dict:
    """Retrieve cached tool results for agent context."""
    session = _session_cache.get(session_id, {})
    if tool == 'report':
        return {
            'configs_data': session.get('configs_data', []),
            'scorer': session.get('scorer', {}),
        }
    key = _TOOL_CONTEXT_KEYS.get(tool)
    return session.get(key, {}) if key else {}


@app.route('/agent/chat', methods=['POST'])
def agent_chat():
    """Send a message to the tool-specific AI agent."""
    try:
        data = request.get_json()
        tool = data.get('tool', '')
        session_id = data.get('session_id', '')
        message = data.get('message', '')

        if not tool or not session_id or not message:
            return jsonify({'error': 'tool, session_id, and message are required'}), 400

        from agents import get_agent
        agent = get_agent(tool)
        ctx = _get_agent_context(tool, session_id)
        result = agent.chat(session_id, message, ctx)
        return jsonify(result)

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Agent error: {e}'}), 500


@app.route('/agent/summary', methods=['POST'])
def agent_summary():
    """Get initial summary when chat opens."""
    try:
        data = request.get_json()
        tool = data.get('tool', '')
        session_id = data.get('session_id', '')

        if not tool or not session_id:
            return jsonify({'error': 'tool and session_id are required'}), 400

        from agents import get_agent
        agent = get_agent(tool)
        ctx = _get_agent_context(tool, session_id)
        result = agent.get_initial_summary(ctx)
        return jsonify(result)

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Agent error: {e}'}), 500


@app.route('/agent/clear', methods=['POST'])
def agent_clear():
    """Clear conversation history for a session."""
    try:
        data = request.get_json()
        tool = data.get('tool', '')
        session_id = data.get('session_id', '')

        if not tool or not session_id:
            return jsonify({'error': 'tool and session_id are required'}), 400

        from agents import get_agent
        agent = get_agent(tool)
        agent.clear_history(session_id)
        return jsonify({'status': 'cleared'})

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Agent error: {e}'}), 500


@app.route('/agent/status', methods=['GET'])
def agent_status():
    """Check if LLM is available and which provider."""
    from agents.llm_provider import is_llm_available, get_provider_name
    return jsonify({
        'llm_available': is_llm_available(),
        'provider': get_provider_name(),
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
