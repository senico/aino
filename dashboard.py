import streamlit as st
import pandas as pd
import sqlite3
import subprocess
import os
import json
import signal
from dotenv import load_dotenv
from database import DB_PATH

# Load environment variables
load_dotenv()

INVENTORY_PATH = "inventory.json"
PARAMS_PATH = "params.json"
DAEMON_PID_FILE = ".daemon_pid"

st.set_page_config(page_title="AINO Command Center", layout="wide")

# --- DAEMON HELPERS ---
def is_daemon_running():
    if not os.path.exists(DAEMON_PID_FILE):
        return False
    try:
        with open(DAEMON_PID_FILE, "r") as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return False

def start_daemon(interval):
    proc = subprocess.Popen(
        ["python3", "main.py", "--inventory", INVENTORY_PATH, "--config", PARAMS_PATH, "--interval", str(interval)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        preexec_fn=os.setpgrp
    )
    with open(DAEMON_PID_FILE, "w") as f:
        f.write(str(proc.pid))
    return proc.pid

def stop_daemon():
    pid = is_daemon_running()
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
            os.remove(DAEMON_PID_FILE)
            return True
        except OSError:
            return False
    return False

# --- FILE HELPERS ---
def load_json(path):
    if not os.path.exists(path): return {}
    with open(path, "r") as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

# --- DATABASE HELPERS ---
def get_audit_findings(site_id):
    conn = sqlite3.connect(DB_PATH)
    query = f"SELECT id, hostname, issue_type, description, severity, acknowledged FROM audit_findings WHERE site_id = '{site_id}'"
    df = pd.read_sql(query, conn)
    conn.close()
    return df

def get_device_state(site_id):
    conn = sqlite3.connect(DB_PATH)
    query = f"SELECT hostname, device_type, parameter_key, parameter_value FROM device_state WHERE site_id = '{site_id}'"
    df = pd.read_sql(query, conn)
    conn.close()
    return df

def get_servicenow_records(site_id, record_type):
    conn = sqlite3.connect(DB_PATH)
    query = f"SELECT record_type, number, short_description, status, device_hostname, assigned_to, summary_notes FROM servicenow_records WHERE site_id = '{site_id}' AND record_type = '{record_type}'"
    df = pd.read_sql(query, conn)
    conn.close()
    return df

MOCK_RECOMMENDATIONS = {
    "ACI_FAULT": """### 🛠️ Recommended Troubleshooting Steps (ACI Fabric Fault):
1. **Verify Interface Link Status**: Check switch optics and cabling on Leaf system eth1/10.
2. **Inspect APIC Controller logs**: Verify fault code F1032.
3. **Check Change Request Status**: Ensure CHG0019283 is actively scheduled before replacing cables to avoid routing alerts.
4. **Run Fabric Diagnostics**: `show interface ethernet 1/10 status` on leaf node.""",
    
    "PHYSICAL_ERROR": """### 🛠️ Recommended Troubleshooting Steps (Physical CRC Errors):
1. **Check Physical Interface Statistics**: Verify CRC and input errors on leaf switch Ethernet1/10.
2. **Test Cable and SFPs**: Swap the transceiver module and clean the fiber connector tips.
3. **Verify Partner Port**: Confirm if waw-pa-fw-01 port1 is set to auto-negotiate link parameters.
4. **Monitor Port Flaps**: Run `show interface Ethernet1/10 counters` on the Nexus switch to verify if errors continue to increment.""",
    
    "SECURITY_VIOLATION": """### 🛠️ Recommended Troubleshooting Steps (Security Policy Violation):
1. **Audit Security Rule Config**: Review the 'Allow-Any-To-Internet' rule on firewall waw-pa-fw-01.
2. **Cross-Reference Migration Schedule**: Ensure the temporary rule is still needed and active under RITM0082731.
3. **Plan Decommissioning**: Schedule automatic decommissioning of this rule to prevent persistent compliance risks.
4. **Inspect Traffic Logs**: Ensure only migration-related traffic is traversing this security rule.""",
    
    "POOL_MEMBER_DOWN": """### 🛠️ Recommended Troubleshooting Steps (F5 Pool Member Down):
1. **Check Pool Member Health**: Verify server health on IP 10.100.4.12:80.
2. **Check App Server Daemon**: Verify if the web service (IIS/Apache/Nginx) is running on the target node.
3. **Confirm Load Balancer Monitors**: Check the HTTP health monitor parameters.
4. **Standby Verification**: Ensure waw-f5-lb-01 primary member is handling all traffic during maintenance.""",
    
    "REDUNDANCY_LOSS": """### 🛠️ Recommended Troubleshooting Steps (F5 Pool Member Down):
1. **Check Pool Member Health**: Verify server health on IP 10.100.4.12:80.
2. **Check App Server Daemon**: Verify if the web service (IIS/Apache/Nginx) is running on the target node.
3. **Confirm Load Balancer Monitors**: Check the HTTP health monitor parameters.
4. **Standby Verification**: Ensure waw-f5-lb-01 primary member is handling all traffic during maintenance.""",

    "SSL_CERT_EXPIRING": """### 🛠️ Recommended Troubleshooting Steps (SSL Certificate Expiry):
1. **Retrieve Current Certificate**: Check expiration of 'star_corp_local' certificate on waw-f5-lb-01.
2. **Generate CSR**: Create a Certificate Signing Request for renewal.
3. **Request Renewal**: Submit the request to your Corporate CA.
4. **Install Certificate**: Bind the renewed certificate to the HTTPS virtual server profile on F5.""",

    "STACK_MEMBER_DOWN": """### 🛠️ Recommended Troubleshooting Steps (Catalyst Stack Member Down):
1. **Verify Stack Cable Connections**: Check the StackWise cabling at the back of waw-cat-sw-01.
2. **Check Member Status**: Run `show switch` or `show switch detail` to see the stack state.
3. **Review Replacement Ticket**: Ensure CHG0019901 is active and has the serial number of the replacement unit.
4. **Provision Member**: Verify configuration provisioning using `switch 2 provision <model>` if replacing hardware.""",

    "BGP_SESSION_DOWN": """### 🛠️ Recommended Troubleshooting Steps (BGP Session Down):
1. **Check Neighbor Connectivity**: Run `ping 192.168.100.1` to verify Layer 3 connectivity to the ISP.
2. **Inspect BGP State**: Run `show ip bgp summary` and verify if the state is Idle, Active, or Connect.
3. **Verify Routing Configuration**: Check if local AS, peer AS, and peer IP are correct.
4. **Contact ISP Support**: If WAN interface is up but BGP session fails, contact the primary ISP gateway NOC."""
}

@st.cache_data
def generate_ai_recommendation(hostname, issue_type, severity, description, rag_context):
    try:
        with open(PARAMS_PATH, 'r') as f:
            config = json.load(f)
        from llm_factory import get_llm
        llm = get_llm("orchestrator_agent", config).with_retry(
            stop_after_attempt=5,
            wait_exponential_jitter=True
        )
        prompt = f"""
        You are a Senior Network Reliability Engineer. An audit detected the following anomaly on device '{hostname}'.
        
        Issue Type: {issue_type}
        Severity: {severity}
        Description: {description}
        
        SharePoint Design Context (RAG):
        {rag_context}
        
        Please provide a concise, step-by-step diagnostic and troubleshooting plan for the network operations center (NOC) team to resolve this discrepancy. Keep it practical, short, and direct.
        """
        response = llm.invoke(prompt)
        if hasattr(response, "content"):
            content = response.content
            if isinstance(content, list):
                text_parts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text_parts.append(part.get("text", ""))
                    elif isinstance(part, str):
                        text_parts.append(part)
                    else:
                        text_parts.append(str(part))
                return "".join(text_parts)
            return str(content)
        return str(response)
    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "quota" in err_msg.lower():
            mock_rec = MOCK_RECOMMENDATIONS.get(issue_type, "Verify device status, check physical interfaces, and inspect local logs.")
            import textwrap
            return textwrap.dedent(f"""\
                ⚠️ **Gemini API Daily Quota Exceeded (Free Tier limit reached)**
                
                We have automatically loaded the local compliance-design recommendation cache:
                
                {mock_rec}
                
                *To restore real-time AI generation, please update `GOOGLE_API_KEY` to a pay-as-you-go key or configure another LLM provider in the System Configuration tab.*""")
        return f"Could not generate AI recommendation: {e}"

# --- UI LOGIC ---
st.subheader("🛡️ AINO: Agentic Network Operations & Diagnostics")
st.markdown("---")

# Sidebar: Site Selection
st.sidebar.subheader("Site Configuration")
inventory = load_json(INVENTORY_PATH)
params = load_json(PARAMS_PATH)

sites_dict = inventory.get("sites", {})
selected_site_id = st.sidebar.selectbox("Select Active Site", list(sites_dict.keys()), index=0)

selected_site_info = sites_dict.get(selected_site_id, {})
st.sidebar.markdown(f"**Name:** {selected_site_info.get('site_name')}")
st.sidebar.markdown(f"**SharePoint path:** `{selected_site_info.get('sharepoint_folder')}`")

if st.sidebar.button("🚀 Run Site Network Audit"):
    with st.spinner(f"Agents running site diagnostics on {selected_site_id}..."):
        result = subprocess.run(["python3", "main.py", "--inventory", INVENTORY_PATH, "--config", PARAMS_PATH], capture_output=True, text=True)
        if result.returncode == 0:
            st.sidebar.success("Audit complete!")
            st.rerun()
        else:
            st.sidebar.error("Scan Execution Failed")
            st.sidebar.code(result.stderr)

# MAIN TABS
tab_mon, tab_inv, tab_settings = st.tabs(["📉 Audit Reports", "🖥️ Active Device Registry", "⚙️ System Configuration"])

with tab_mon:
    if selected_site_id:
        findings = get_audit_findings(selected_site_id)
        
        # Calculate statistics
        critical_count = len(findings[findings['severity'] == 'CRITICAL'])
        high_count = len(findings[findings['severity'] == 'HIGH'])
        medium_count = len(findings[findings['severity'] == 'MEDIUM'])
        
        col1, col2, col3, col4 = st.columns(4)
        with col1: st.metric("Total Issues", len(findings))
        with col2: st.metric("🔴 Critical Alerts", critical_count)
        with col3: st.metric("🟠 High Risks", high_count)
        with col4: st.metric("🟡 Medium Warnings", medium_count)

        # Table 1: Issues
        st.markdown("#### 🚨 Detected Anomalies & Compliance Findings (Issues)")
        if not findings.empty:
            def style_row(row):
                if int(row['acknowledged']) == 1:
                    return ['text-decoration: line-through; color: #888; opacity: 0.6;'] * len(row)
                else:
                    styles = [''] * len(row)
                    val = row['severity']
                    if val == 'CRITICAL': color = 'background-color: #FF4B4B; color: black; font-weight: bold;'
                    elif val == 'HIGH': color = 'background-color: #FFA500; color: black; font-weight: bold;'
                    elif val == 'MEDIUM': color = 'background-color: #F4D03F; color: black; font-weight: bold;'
                    else: color = 'background-color: #5DADE2; color: black; font-weight: bold;'
                    styles[row.index.get_loc('severity')] = color
                    return styles
                
            selection = st.dataframe(
                findings.style.apply(style_row, axis=1), 
                width="stretch",
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                column_config={
                    "id": None,
                    "acknowledged": None,
                    "severity": st.column_config.TextColumn("Sev", width=20),
                    "hostname": st.column_config.TextColumn("Device", width=50),
                    "issue_type": st.column_config.TextColumn("Category", width=50),
                    "description": st.column_config.TextColumn("Description")
                }
            )
            
            # Show details if selected
            selected_rows = []
            if selection:
                if hasattr(selection, "selection") and hasattr(selection.selection, "rows"):
                    selected_rows = selection.selection.rows
                elif isinstance(selection, dict) and "selection" in selection:
                    selected_rows = selection["selection"].get("rows", [])
                elif isinstance(selection, dict) and "rows" in selection:
                    selected_rows = selection.get("rows", [])
            
            if selected_rows:
                selected_idx = selected_rows[0]
                selected_finding = findings.iloc[selected_idx]
                
                st.markdown("##### 🔍 Detailed Audit Analysis & Context")
                
                with st.container(border=True):
                    col_det1, col_det2 = st.columns([3, 1])
                    with col_det1:
                        st.markdown(f"**Device:** `{selected_finding['hostname']}` | **Category:** `{selected_finding['issue_type']}`")
                        st.markdown(f"**Observation:** {selected_finding['description']}")
                    with col_det2:
                        st.metric("Severity", selected_finding['severity'])
                        
                        # Inline checkbox in details panel to toggle acknowledgment
                        finding_id = int(selected_finding['id'])
                        current_ack = int(selected_finding['acknowledged']) == 1
                        
                        new_ack_val = st.checkbox("Acknowledge", value=current_ack, key=f"check_ack_{finding_id}")
                        if new_ack_val != current_ack:
                            conn = sqlite3.connect(DB_PATH)
                            conn.execute("UPDATE audit_findings SET acknowledged = ? WHERE id = ?", (1 if new_ack_val else 0, finding_id))
                            conn.commit()
                            conn.close()
                            st.rerun()

                    # 1. RAG Context Retrieval
                    context = ""
                    with st.expander("📖 View Retrieved Design Context (RAG)", expanded=False):
                        with st.spinner("Retrieving LLD/HLD guidelines..."):
                            try:
                                from rag_engine import retrieve_context
                                q = f"Policy guidelines cabling rules or transceivers for {selected_finding['hostname']} {selected_finding['issue_type']} {selected_finding['description']}"
                                context = retrieve_context(q, selected_site_id, k=2)
                                if context:
                                    st.markdown(
                                        f"""
                                        <div class="rag-container" style="font-size: 11px; max-height: 180px; overflow-y: auto; border: 1px solid rgba(49, 51, 63, 0.2); padding: 10px; border-radius: 4px;">
                                            <style>
                                                .rag-container h1, .rag-container h2, .rag-container h3, .rag-container h4, .rag-container h5, .rag-container h6 {{
                                                    font-size: 12px !important;
                                                    font-weight: bold !important;
                                                    margin-top: 6px !important;
                                                    margin-bottom: 4px !important;
                                                    border-bottom: none !important;
                                                }}
                                                .rag-container p, .rag-container li, .rag-container div {{
                                                    font-size: 11px !important;
                                                    margin-top: 2px !important;
                                                    margin-bottom: 2px !important;
                                                }}
                                            </style>
                                            {context}
                                        </div>
                                        """,
                                        unsafe_allow_html=True
                                    )
                                else:
                                    st.write("No matching HLD/LLD design guidelines found in SharePoint.")
                            except Exception as e:
                                st.write(f"Could not retrieve RAG design documents: {e}")
                            
                    # 2. ServiceNow Correlation (Cross-correlate Changes, RITMs, and Incidents by ticket reference or device name)
                    import re
                    tickets_found = []
                    
                    # Search for ticket numbers in description (including INCs)
                    ticket_matches = re.findall(r'(CHG\d+|RITM\d+|INC\d+)', selected_finding['description'], re.IGNORECASE)
                    for m in ticket_matches:
                        tickets_found.append(m.upper())
                        
                    conn = sqlite3.connect(DB_PATH)
                    device = selected_finding['hostname']
                    
                    query = f"SELECT record_type, number, short_description, status, device_hostname, assigned_to, summary_notes FROM servicenow_records WHERE site_id = '{selected_site_id}'"
                    sn_df = pd.read_sql(query, conn)
                    conn.close()
                    
                    correlated_tickets = pd.DataFrame()
                    if not sn_df.empty:
                        is_correlated = sn_df['number'].isin(tickets_found)
                        if device:
                            is_correlated = is_correlated | (sn_df['device_hostname'].str.lower() == device.lower())
                        correlated_tickets = sn_df[is_correlated]
                    
                    if not correlated_tickets.empty:
                        st.markdown(f"**🎫 Correlated ServiceNow Tickets ({len(correlated_tickets)} found):**")
                        st.dataframe(
                            correlated_tickets, 
                            width="stretch", 
                            hide_index=True,
                            column_config={"summary_notes": None}
                        )
                    else:
                        st.info("No active ServiceNow Change Requests, RITMs, or Incidents correlated with this anomaly.")

                    # 3. AI Troubleshooting Recommendation
                    st.markdown("**💡 AI-Generated Troubleshooting Recommendation:**")
                    with st.spinner("Analyzing discrepancy and generating solution..."):
                        recommendation = generate_ai_recommendation(
                            selected_finding['hostname'],
                            selected_finding['issue_type'],
                            selected_finding['severity'],
                            selected_finding['description'],
                            context
                        )
                        with st.container(border=True):
                            st.markdown(recommendation)
        else:
            st.success("All systems green. No active anomalies or configuration drift detected.")

        # Fetch ServiceNow tables
        chg_df = get_servicenow_records(selected_site_id, "CHANGE")
        ritm_df = get_servicenow_records(selected_site_id, "RITM")
        inc_df = get_servicenow_records(selected_site_id, "INC")

        def get_selected_row_index(selection):
            if selection:
                if hasattr(selection, "selection") and hasattr(selection.selection, "rows"):
                    rows = selection.selection.rows
                    if rows: return rows[0]
                elif isinstance(selection, dict) and "selection" in selection:
                    rows = selection["selection"].get("rows", [])
                    if rows: return rows[0]
                elif isinstance(selection, dict) and "rows" in selection:
                    rows = selection.get("rows", [])
                    if rows: return rows[0]
            return None

        # Table 2: CHANGES
        st.markdown("#### 🎫 Active ServiceNow Change Requests (CHANGEs)")
        if not chg_df.empty:
            selection_chg = st.dataframe(
                chg_df, 
                width="stretch", 
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="chg_table_select",
                column_config={"summary_notes": None}
            )
            idx = get_selected_row_index(selection_chg)
            if idx is not None:
                selected_chg = chg_df.iloc[idx]
                st.markdown("##### 🔍 Detailed ServiceNow Change Analysis")
                with st.container(border=True):
                    col_det1, col_det2 = st.columns([3, 1])
                    with col_det1:
                        st.markdown(f"**Ticket:** `{selected_chg['number']}` | **Category:** `{selected_chg['record_type']}`")
                        st.markdown(f"**Description:** {selected_chg['short_description']}")
                        st.markdown("---")
                        st.markdown(f"**Summary / Implementation Notes:**\n\n{selected_chg['summary_notes']}")
                    with col_det2:
                        st.metric("Status", selected_chg['status'])
                        st.markdown(f"**Assigned To:**\n`{selected_chg['assigned_to']}`")
                        st.markdown(f"**Target Device:**\n`{selected_chg['device_hostname']}`")
        else:
            st.info("No active Change Requests registered for this site.")

        # Table 3: RITMs
        st.markdown("#### 🎫 Active ServiceNow Requested Items (RITMs)")
        if not ritm_df.empty:
            selection_ritm = st.dataframe(
                ritm_df, 
                width="stretch", 
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="ritm_table_select",
                column_config={"summary_notes": None}
            )
            idx = get_selected_row_index(selection_ritm)
            if idx is not None:
                selected_ritm = ritm_df.iloc[idx]
                st.markdown("##### 🔍 Detailed ServiceNow Request Analysis")
                with st.container(border=True):
                    col_det1, col_det2 = st.columns([3, 1])
                    with col_det1:
                        st.markdown(f"**Ticket:** `{selected_ritm['number']}` | **Category:** `{selected_ritm['record_type']}`")
                        st.markdown(f"**Description:** {selected_ritm['short_description']}")
                        st.markdown("---")
                        st.markdown(f"**Summary / Implementation Notes:**\n\n{selected_ritm['summary_notes']}")
                    with col_det2:
                        st.metric("Status", selected_ritm['status'])
                        st.markdown(f"**Assigned To:**\n`{selected_ritm['assigned_to']}`")
                        st.markdown(f"**Target Device:**\n`{selected_ritm['device_hostname']}`")
        else:
            st.info("No active Requested Items registered for this site.")

        # Table 4: INCIDENTs
        st.markdown("#### 🎫 Active ServiceNow Incidents (INCs)")
        if not inc_df.empty:
            selection_inc = st.dataframe(
                inc_df, 
                width="stretch", 
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="inc_table_select",
                column_config={"summary_notes": None}
            )
            idx = get_selected_row_index(selection_inc)
            if idx is not None:
                selected_inc = inc_df.iloc[idx]
                st.markdown("##### 🔍 Detailed ServiceNow Incident Analysis")
                with st.container(border=True):
                    col_det1, col_det2 = st.columns([3, 1])
                    with col_det1:
                        st.markdown(f"**Ticket:** `{selected_inc['number']}` | **Category:** `{selected_inc['record_type']}`")
                        st.markdown(f"**Description:** {selected_inc['short_description']}")
                        st.markdown("---")
                        st.markdown(f"**Summary / Implementation Notes:**\n\n{selected_inc['summary_notes']}")
                    with col_det2:
                        st.metric("Status", selected_inc['status'])
                        st.markdown(f"**Assigned To:**\n`{selected_inc['assigned_to']}`")
                        st.markdown(f"**Target Device:**\n`{selected_inc['device_hostname']}`")
        else:
            st.info("No active Incidents registered for this site.")

with tab_inv:
    st.subheader(f"Operational Device Database - {selected_site_info.get('site_name')}")
    st.write("Current cached configuration and runtime variables retrieved by specialized network agents.")
    
    device_states = get_device_state(selected_site_id)
    if not device_states.empty:
        st.dataframe(device_states, hide_index=True)
    else:
        st.info("No cached device state available yet. Run the network audit cycle to pull stats.")

with tab_settings:
    st.subheader("AI Agent Configuration")
    st.write("Tune models and API keys for AINO Orchestrator and Specialized Agents.")
    
    current_llm = params.get("llm_config", {})
    
    with st.form("agent_settings"):
        for agent, cfg in current_llm.items():
            st.markdown(f"**🤖 {agent.replace('_', ' ').title()}**")
            col_p, col_m, col_t = st.columns([1,2,1])
            with col_p:
                providers = ["google", "openai", "anthropic", "custom", "ollama"]
                new_provider = st.selectbox("Provider", providers, index=providers.index(cfg["provider"]) if cfg["provider"] in providers else 0, key=f"{agent}_p")
            with col_m:
                new_model = st.text_input("Model Name", cfg["model"], key=f"{agent}_m")
            with col_t:
                new_temp = st.slider("Temperature", 0.0, 1.0, float(cfg["temperature"]), key=f"{agent}_t")
            
            # Update values
            params["llm_config"][agent]["provider"] = new_provider
            params["llm_config"][agent]["model"] = new_model
            params["llm_config"][agent]["temperature"] = new_temp
            
        if st.form_submit_button("Save LLM Configuration"):
            save_json(PARAMS_PATH, params)
            st.success("Configuration saved to params.json!")

    st.markdown("---")
    st.subheader("🕒 Autonomous Background Polling")
    st.write("Enable the background daemon to query device APIs, scan SharePoint documentation, and sync ServiceNow registry records in a loop.")
    
    running_pid = is_daemon_running()
    
    col_status, col_action = st.columns([2,1])
    
    with col_status:
        if running_pid:
            st.success(f"🟢 Active Daemon Running (PID: {running_pid})")
        else:
            st.info("🔴 Daemon scheduler is currently stopped")
            
    with col_action:
        if running_pid:
            if st.button("⏹️ Stop Background Daemon"):
                if stop_daemon():
                    st.success("Daemon stopped.")
                    st.rerun()
        else:
            interval = st.slider("Scan Interval (Seconds)", 10, 3600, 60)
            if st.button("▶️ Start Background Daemon"):
                new_pid = start_daemon(interval)
                st.success(f"Daemon started successfully (PID: {new_pid})")
                st.rerun()
