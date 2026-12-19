// CitePilot Agent mobile and web app.
// Author: Aryanmouli Cherupalli. A research desk in deep teal and amber:
// add sources, ask in plain words, and every claim comes back with a
// citation. Gemini governs general synthesis when a key is present;
// without one the app runs in clearly labelled offline demo mode.

import AsyncStorage from '@react-native-async-storage/async-storage';
import { LinearGradient } from 'expo-linear-gradient';
import { useEffect, useRef, useState } from 'react';
import {
  Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View,
} from 'react-native';
import { blankState, handle } from '../lib/engine';
import type { CiteState } from '../lib/engine';
import { geminiAnswer } from '../lib/gemini';

const STATE_KEY = 'citepilot-state-v1';
const KEY_KEY = 'citepilot-gemini-key';

interface Message { who: 'you' | 'cite'; text: string; meta?: string }

const QUICK = [
  ['Sample sources', 'sample sources'],
  ['Ask solar cost', 'ask what does solar cost per watt?'],
  ['Brief', 'brief'],
  ['Compare S1 S2', 'compare S1 and S2'],
  ['Credibility S1', 'credibility S1'],
  ['Follow ups', 'follow up questions'],
  ['Briefing', 'briefing'],
  ['Help', 'help'],
] as const;

export default function CitePilotScreen() {
  const [state, setState] = useState<CiteState>(blankState());
  const [messages, setMessages] = useState<Message[]>([
    {
      who: 'cite',
      text: 'I am CitePilot, your research assistant. Add sources, then ask. Every claim I make carries a citation, and I say plainly when your sources do not cover a question.',
    },
  ]);
  const [input, setInput] = useState('');
  const [geminiKey, setGeminiKey] = useState('');
  const [mode, setMode] = useState('offline demo mode (no Gemini key set)');
  const [voiceOut, setVoiceOut] = useState(false);
  const scrollRef = useRef<any>(null);
  const stateRef = useRef(state);
  useEffect(() => { stateRef.current = state; }, [state]);

  useEffect(() => {
    (async () => {
      try {
        const saved = await AsyncStorage.getItem(STATE_KEY);
        if (saved) setState({ ...blankState(), ...JSON.parse(saved) });
        const savedKey = await AsyncStorage.getItem(KEY_KEY);
        if (savedKey) {
          setGeminiKey(savedKey);
          setMode('live (Gemini governing)');
        }
      } catch {
        // fresh start is fine
      }
    })();
  }, []);

  async function persist(next: CiteState) {
    setState(next);
    try {
      await AsyncStorage.setItem(STATE_KEY, JSON.stringify(next));
    } catch {
      // state still lives for this session
    }
  }

  function speak(text: string) {
    if (Platform.OS === 'web' && typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
    }
  }

  async function run(command: string) {
    const clean = command.trim();
    if (!clean) return;
    setMessages((prev) => [...prev, { who: 'you', text: clean }]);
    // Local source tools first. Only general synthesis reaches Gemini.
    let out = handle(stateRef.current, clean, { mode });
    if (out.tool === 'answer') {
      const gemini = await geminiAnswer(clean, stateRef.current.preferences, geminiKey);
      if (gemini.mode === 'live' && gemini.text) {
        setMode('live (Gemini governing)');
        out = handle(stateRef.current, clean, {
          mode: 'live (Gemini governing)', geminiAnswer: gemini.text,
        });
      } else if (geminiKey) {
        out = {
          ...out,
          reply: 'Your Gemini key could not be used, so I answered in offline demo mode. ' + out.reply,
          verified: false,
        };
      }
    }
    // Live verification: re-read what was persisted and confirm it matches.
    await persist(out.state);
    let verified = out.verified;
    try {
      const reread = await AsyncStorage.getItem(STATE_KEY);
      if (reread) verified = verified && JSON.stringify(JSON.parse(reread)) === JSON.stringify(out.state);
    } catch {
      verified = false;
    }
    setMessages((prev) => [...prev, {
      who: 'cite',
      text: out.reply,
      meta: `${out.plan} · ${out.tool} · ${verified ? 'verified against stored state' : 'not verified'} · ${out.mode}`,
    }]);
    if (voiceOut) speak(out.reply);
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 80);
  }

  function voiceInput() {
    if (Platform.OS !== 'web' || typeof window === 'undefined') {
      setMessages((prev) => [...prev, {
        who: 'cite',
        text: 'Voice input uses your browser voice on the web version. Here, typed input works everywhere.',
      }]);
      return;
    }
    const Recognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!Recognition) {
      setMessages((prev) => [...prev, {
        who: 'cite',
        text: 'This browser has no voice recognition, so typed input is the way here.',
      }]);
      return;
    }
    const recognition = new Recognition();
    recognition.lang = 'en-US';
    recognition.onresult = (event: any) => {
      const heard = event.results[0][0].transcript;
      run(heard);
    };
    recognition.start();
  }

  async function saveKey(key: string) {
    setGeminiKey(key);
    setMode(key.trim() ? 'live (Gemini governing)' : 'offline demo mode (no Gemini key set)');
    try {
      await AsyncStorage.setItem(KEY_KEY, key.trim());
    } catch {
      // key still works for this session
    }
  }

  return (
    <LinearGradient colors={['#062A2E', '#0B3B40', '#041E21']} style={styles.screen}>
      <View style={styles.header}>
        <Text style={styles.bracket}>[ CitePilot ]</Text>
        <Text style={styles.tagline}>Research answers with a citation on every claim.</Text>
        <Text style={styles.mode}>{mode}</Text>
      </View>

      <View style={styles.shelf}>
        <Text style={styles.shelfTitle}>Source shelf · {state.sources.length} source(s)</Text>
        {state.sources.length === 0 ? (
          <Text style={styles.shelfEmpty}>Empty. Tap Sample sources, or add source with a title and text.</Text>
        ) : (
          state.sources.map((source) => (
            <Pressable key={source.id} onPress={() => run(`summarize ${source.id}`)}>
              <Text style={styles.shelfItem}>[{source.id}] {source.title}</Text>
            </Pressable>
          ))
        )}
      </View>

      <ScrollView ref={scrollRef} style={styles.feed} contentContainerStyle={styles.feedInner}>
        {messages.map((message, index) => (
          <View
            key={index}
            style={[styles.bubble, message.who === 'you' ? styles.you : styles.cite]}
          >
            <Text style={[styles.bubbleText, message.who === 'cite' && styles.citeText]}>{message.text}</Text>
            {message.meta ? <Text style={styles.meta}>{message.meta}</Text> : null}
          </View>
        ))}
      </ScrollView>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.quickRow}>
        {QUICK.map(([label, command]) => (
          <Pressable key={label} style={styles.chip} onPress={() => run(command)}>
            <Text style={styles.chipText}>{label}</Text>
          </Pressable>
        ))}
      </ScrollView>

      <View style={styles.inputRow}>
        <TextInput
          style={styles.input}
          value={input}
          onChangeText={setInput}
          placeholder="Ask, or add source Title: text..."
          placeholderTextColor="#7FB5AC"
          onSubmitEditing={() => { run(input); setInput(''); }}
          returnKeyType="send"
        />
        <Pressable style={styles.voiceButton} onPress={voiceInput}>
          <Text style={styles.voiceText}>Voice</Text>
        </Pressable>
        <Pressable
          style={styles.sendButton}
          onPress={() => { run(input); setInput(''); }}
        >
          <Text style={styles.sendText}>Ask</Text>
        </Pressable>
      </View>

      <View style={styles.footer}>
        <TextInput
          style={styles.keyInput}
          value={geminiKey}
          onChangeText={saveKey}
          placeholder="Optional: paste your free Gemini key for live synthesis"
          placeholderTextColor="#7FB5AC"
          secureTextEntry
          autoCapitalize="none"
        />
        <Pressable style={styles.chip} onPress={() => setVoiceOut(!voiceOut)}>
          <Text style={styles.chipText}>{voiceOut ? 'Voice out: on' : 'Voice out: off'}</Text>
        </Pressable>
      </View>
      <Text style={styles.credit}>Built by Aryanmouli Cherupalli · answers cite your sources or say so plainly</Text>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, paddingTop: 52, paddingHorizontal: 18, paddingBottom: 16 },
  header: { marginBottom: 10 },
  bracket: {
    color: '#F5C66B', fontSize: 30, fontFamily: 'SpaceGrotesk_700Bold', letterSpacing: 0.5,
  },
  tagline: { color: '#E8F4F2', fontSize: 14, fontFamily: 'Inter_400Regular', marginTop: 2 },
  mode: { color: '#9AD1C8', fontSize: 12, fontFamily: 'Inter_600SemiBold', marginTop: 4 },
  shelf: {
    backgroundColor: 'rgba(245,198,107,0.08)', borderColor: 'rgba(245,198,107,0.35)',
    borderWidth: 1, borderRadius: 14, padding: 12, marginBottom: 10,
  },
  shelfTitle: { color: '#F5C66B', fontSize: 13, fontFamily: 'Inter_700Bold' },
  shelfEmpty: { color: '#9AD1C8', fontSize: 13, fontFamily: 'Inter_400Regular', marginTop: 4 },
  shelfItem: { color: '#E8F4F2', fontSize: 13, fontFamily: 'Inter_600SemiBold', marginTop: 5 },
  feed: { flex: 1 },
  feedInner: { paddingBottom: 8 },
  bubble: { borderRadius: 16, padding: 13, marginBottom: 9, maxWidth: '94%' },
  you: { alignSelf: 'flex-end', backgroundColor: '#F5C66B' },
  cite: {
    alignSelf: 'flex-start', backgroundColor: 'rgba(232,244,242,0.07)',
    borderColor: 'rgba(154,209,200,0.25)', borderWidth: 1,
  },
  bubbleText: { color: '#0A2E33', fontSize: 14, lineHeight: 20, fontFamily: 'Inter_400Regular' },
  citeText: { color: '#E8F4F2' },
  meta: { color: '#7FB5AC', fontSize: 10, fontFamily: 'Inter_400Regular', marginTop: 7 },
  quickRow: { flexGrow: 0, marginVertical: 8 },
  chip: {
    backgroundColor: 'rgba(154,209,200,0.14)', borderRadius: 999,
    paddingHorizontal: 13, paddingVertical: 8, marginRight: 8,
  },
  chipText: { color: '#E8F4F2', fontSize: 12, fontFamily: 'Inter_600SemiBold' },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: {
    flex: 1, backgroundColor: 'rgba(232,244,242,0.09)', color: '#E8F4F2',
    borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12,
    fontSize: 14, fontFamily: 'Inter_400Regular',
  },
  voiceButton: {
    backgroundColor: 'rgba(154,209,200,0.18)', borderRadius: 14,
    paddingHorizontal: 14, paddingVertical: 12,
  },
  voiceText: { color: '#E8F4F2', fontSize: 13, fontFamily: 'Inter_700Bold' },
  sendButton: {
    backgroundColor: '#F5C66B', borderRadius: 14,
    paddingHorizontal: 18, paddingVertical: 12,
  },
  sendText: { color: '#062A2E', fontSize: 13, fontFamily: 'Inter_700Bold' },
  footer: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10 },
  keyInput: {
    flex: 1, backgroundColor: 'rgba(232,244,242,0.06)', color: '#E8F4F2',
    borderRadius: 12, paddingHorizontal: 12, paddingVertical: 9,
    fontSize: 12, fontFamily: 'Inter_400Regular',
  },
  credit: { color: '#7FB5AC', fontSize: 11, fontFamily: 'Inter_400Regular', marginTop: 10, textAlign: 'center' },
});
